"""user 表查询与写入：设备身份用户，供 /api/me 与管理端用户管理使用。

分层位置：repository 层，只负责参数化 SQL 与行映射，不含业务规则。
依赖方向：api / auth → 本模块 → db / utils / errors。
关键约束：
- get_or_create_by_device 用 INSERT IGNORE + SELECT 处理并发首访，避免 1062 冲突；
- device_id 对外一律脱敏，完整值只留库内与鉴权使用；
- PUT /api/me 只改 nickname/avatar，status 只能由管理端改。
"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value
from ..errors import BizError
from ..utils import fmt_time, mask_device_id


def _row(row: dict, *, mask: bool = True) -> dict:
    """把数据库行裁成接口字段；默认把 device_id 脱敏。"""
    return {
        "id": row["id"],
        "device_id": mask_device_id(row["device_id"]) if mask else row["device_id"],
        "nickname": row["nickname"],
        "avatar": row["avatar"],
        "status": row["status"],
        "create_time": fmt_time(row["create_time"]),
        "last_active_time": fmt_time(row["last_active_time"]),
    }


def get_by_device(device_id: str) -> dict | None:
    """按设备号查用户，返回脱敏后的行；没有返回 None。"""
    row = fetch_one("SELECT * FROM `user` WHERE device_id = %s", (device_id,))
    return _row(row) if row else None


def get_or_create_by_device(device_id: str) -> dict:
    """设备首次访问自动建用户；并发下靠 INSERT IGNORE + SELECT 保证唯一。

    返回脱敏后的用户行，供 device_required 放进 g.user。
    """
    # INSERT IGNORE 撞唯一键时不报错，rowcount=0；随后 SELECT 拿到已有行
    execute(
        "INSERT IGNORE INTO `user` (device_id) VALUES (%s)",
        (device_id,),
    )
    # 顺手刷新活跃时间（写操作本身会提交；停用用户读接口也会更新，属预期）
    execute(
        "UPDATE `user` SET last_active_time = NOW() WHERE device_id = %s",
        (device_id,),
    )
    row = fetch_one("SELECT * FROM `user` WHERE device_id = %s", (device_id,))
    if not row:
        # 极端情况：插入被忽略又查不到，说明数据异常，抛 500 交给兜底处理
        raise BizError(500, "用户初始化失败")
    return _row(row)


def get_by_id(user_id: int, *, mask: bool = True) -> dict | None:
    """按主键查用户，管理端启停校验用；mask=False 时返回完整 device_id（库内）。"""
    row = fetch_one("SELECT * FROM `user` WHERE id = %s", (user_id,))
    return _row(row, mask=mask) if row else None


def update_profile(user_id: int, data: dict) -> None:
    """只更新 nickname/avatar；字段为空时保持原值（PUT 允许只传其一）。"""
    sets: list[str] = []
    params: list = []
    if "nickname" in data:
        nickname = str(data["nickname"] or "").strip()
        if nickname:
            if len(nickname) > 50:
                raise BizError(400, "参数错误", errors=[{"field": "nickname", "message": "最多 50 字"}])
            sets.append("nickname = %s")
            params.append(nickname)
    if "avatar" in data:
        avatar = str(data["avatar"] or "").strip()
        if len(avatar) > 255:
            raise BizError(400, "参数错误", errors=[{"field": "avatar", "message": "地址过长"}])
        sets.append("avatar = %s")
        params.append(avatar)
    if not sets:
        return
    params.append(user_id)
    execute(f"UPDATE `user` SET {', '.join(sets)} WHERE id = %s", params)


def set_status(user_id: int, status: int) -> None:
    """管理端启停用户；不存在抛 404。"""
    if not get_by_id(user_id, mask=False):
        raise BizError(404, "用户不存在")
    execute("UPDATE `user` SET status = %s WHERE id = %s", (status, user_id))


def list_users(*, page: int, page_size: int, keyword: str = "", status: int | None = None) -> tuple[list[dict], int]:
    """管理端用户分页列表，支持昵称/设备号关键字与状态筛选；device_id 脱敏。"""
    clauses: list[str] = []
    params: list = []
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    if keyword:
        clauses.append("(nickname LIKE %s OR device_id LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(fetch_value(f"SELECT COUNT(*) FROM `user` {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT * FROM `user` {where_sql} ORDER BY id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total
