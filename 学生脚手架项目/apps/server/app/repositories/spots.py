"""scenic_spot 表查询：SQL 与“数据库行 → 接口字段”的映射统一收敛在这里。

分层位置：repository 层，只负责参数化 SQL 与行映射，不含业务规则。
依赖方向：api → 本模块 → db / utils；不反向导入 api。
关键约束：
- 动态 WHERE 只拼代码里的常量片段，用户输入一律进 params 走 %s，杜绝 SQL 注入。
- COUNT(*) 与 SELECT 共用同一份条件，保证 total 与 list 一致。
- Decimal 坐标转 float，时间经 fmt_time 转成接口约定的字符串。
"""

from __future__ import annotations

import pymysql

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..errors import BizError
from ..utils import fmt_time


def _row(row: dict) -> dict:
    """把数据库行裁成接口字段：坐标转 float、时间转字符串、布尔规范化。"""
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "district": row["district"],
        "lng": float(row["lng"]),
        "lat": float(row["lat"]),
        "address": row["address"],
        "open_time": row["open_time"],
        "ticket": row["ticket"],
        "image": row["image"],
        "summary": row["summary"],
        "description": row["description"],
        "status": row["status"],
        "is_recommend": bool(row["is_recommend"]),
        "sort_order": row["sort_order"],
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }


def _build_where(
    *,
    keyword: str,
    district: str,
    category: str,
    recommend: int | None,
    status: int | None,
    published_only: bool,
) -> tuple[str, list]:
    """拼 WHERE 条件与参数；只拼固定片段，用户输入全部进 params。"""
    clauses: list[str] = []
    params: list = []
    if published_only:
        clauses.append("status = 1")
    elif status is not None:
        clauses.append("status = %s")
        params.append(status)
    if keyword:
        clauses.append("(name LIKE %s OR summary LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    if district:
        clauses.append("district = %s")
        params.append(district)
    if category:
        clauses.append("category = %s")
        params.append(category)
    if recommend is not None:
        clauses.append("is_recommend = %s")
        params.append(recommend)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def list_spots(
    *,
    page: int,
    page_size: int,
    keyword: str = "",
    district: str = "",
    category: str = "",
    recommend: int | None = None,
    status: int | None = None,
    published_only: bool = True,
) -> tuple[list[dict], int]:
    """分页查询景点，返回 (行列表, 总数)。公开端只看上架，管理端可查全部。

    排序固定 sort_order ASC, id ASC，与任务二接口约定一致。
    """
    where_sql, params = _build_where(
        keyword=keyword,
        district=district,
        category=category,
        recommend=recommend,
        status=status,
        published_only=published_only,
    )
    total = int(fetch_value(f"SELECT COUNT(*) FROM scenic_spot {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT * FROM scenic_spot {where_sql} "
        "ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def get_by_id(spot_id: int, *, published_only: bool = False) -> dict | None:
    """按主键查景点详情；published_only=True 时下架景点视作不存在。"""
    sql = "SELECT * FROM scenic_spot WHERE id = %s"
    params: list = [spot_id]
    if published_only:
        sql += " AND status = 1"
    row = fetch_one(sql, params)
    return _row(row) if row else None


def get_by_name(name: str) -> dict | None:
    """按名称查景点，导入/重名校验用。"""
    row = fetch_one("SELECT * FROM scenic_spot WHERE name = %s", (name,))
    return _row(row) if row else None


def list_guides(spot_id: int, *, page: int = 1, page_size: int = 100) -> tuple[list[dict], int]:
    """查某个上架景点的讲解词，返回 (行列表, 总数)。无讲解词时返回空列表。"""
    where = "WHERE spot_id = %s"
    total = int(fetch_value(f"SELECT COUNT(*) FROM guide_text {where}", (spot_id,), default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT id, spot_id, title, content, source, sort_order, create_time, update_time "
        f"FROM guide_text {where} ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
        [spot_id, page_size, offset],
    )
    items = [
        {
            "id": row["id"],
            "spot_id": row["spot_id"],
            "title": row["title"],
            "content": row["content"],
            "source": row["source"],
            "sort_order": row["sort_order"],
            "create_time": fmt_time(row["create_time"]),
            "update_time": fmt_time(row["update_time"]),
        }
        for row in rows
    ]
    return items, total


def is_favorite(user_id: int, spot_id: int) -> bool:
    """查某用户是否收藏了某景点；未收藏返回 False。任务三接入用户身份后复用。"""
    row = fetch_one(
        "SELECT id FROM favorite WHERE user_id = %s AND spot_id = %s LIMIT 1",
        (user_id, spot_id),
    )
    return row is not None


def stats() -> dict:
    """汇总景点与讲解词数量，供管理端工作台展示。

    一次查询出景点总数、上架数、推荐数，另查讲解词总数；都转成 int 避免 Decimal。
    """
    row = fetch_one(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) AS published,
               SUM(CASE WHEN is_recommend = 1 THEN 1 ELSE 0 END) AS recommended
        FROM scenic_spot
        """
    ) or {}
    guide_count = fetch_value("SELECT COUNT(*) FROM guide_text", default=0)
    return {
        "spots": int(row.get("total") or 0),
        "published": int(row.get("published") or 0),
        "recommended": int(row.get("recommended") or 0),
        "guides": int(guide_count or 0),
    }


# 景点可写字段（create_time / update_time 由数据库默认值维护）
WRITABLE_COLUMNS = [
    "name", "category", "district", "lng", "lat", "address", "open_time",
    "ticket", "image", "summary", "description", "status", "is_recommend", "sort_order",
]


def _spot_values(data: dict) -> list:
    """把接口传入的 dict 规整成 WRITABLE_COLUMNS 顺序的参数列表。

    必填字段在 api 层已校验；这里负责类型转换，数值型非法时抛 BizError(400)。
    """
    try:
        return [
            str(data["name"]).strip(),
            str(data["category"]).strip(),
            str(data["district"]).strip(),
            float(data["lng"]),
            float(data["lat"]),
            str(data.get("address", "") or "").strip(),
            str(data.get("open_time", "") or "").strip(),
            str(data.get("ticket", "") or "").strip(),
            str(data.get("image", "") or "").strip(),
            str(data["summary"]).strip(),
            str(data.get("description", "") or "").strip(),
            int(data.get("status", 1)),
            int(data.get("is_recommend", 0)),
            int(data.get("sort_order", 0)),
        ]
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "lng/lat/status/sort_order", "message": "数值格式不正确"}]) from exc


def exists(spot_id: int) -> bool:
    """景点是否存在；增删改前判 404 用。"""
    return fetch_one("SELECT id FROM scenic_spot WHERE id = %s", (spot_id,)) is not None


def create_spot(data: dict) -> int:
    """新增景点，返回自增 id；重名（uk_name 冲突）转 409。"""
    try:
        return insert(
            f"INSERT INTO scenic_spot ({', '.join(WRITABLE_COLUMNS)}) "
            f"VALUES ({', '.join(['%s'] * len(WRITABLE_COLUMNS))})",
            _spot_values(data),
        )
    except pymysql.err.IntegrityError as exc:
        if exc.args and exc.args[0] == 1062:
            raise BizError(409, "景点名称已存在") from exc
        raise


def update_spot(spot_id: int, data: dict) -> None:
    """整体更新景点；不存在抛 404，重名转 409。"""
    if not exists(spot_id):
        raise BizError(404, "景点不存在")
    assignments = ", ".join(f"{column} = %s" for column in WRITABLE_COLUMNS)
    try:
        execute(
            f"UPDATE scenic_spot SET {assignments} WHERE id = %s",
            [*_spot_values(data), spot_id],
        )
    except pymysql.err.IntegrityError as exc:
        if exc.args and exc.args[0] == 1062:
            raise BizError(409, "景点名称已存在") from exc
        raise


def set_status(spot_id: int, status: int) -> None:
    """上下架；不存在抛 404。"""
    if not exists(spot_id):
        raise BizError(404, "景点不存在")
    execute("UPDATE scenic_spot SET status = %s WHERE id = %s", (status, spot_id))


def set_sort(spot_id: int, sort_order: int) -> None:
    """修改排序值；不存在抛 404。"""
    if not exists(spot_id):
        raise BizError(404, "景点不存在")
    execute("UPDATE scenic_spot SET sort_order = %s WHERE id = %s", (sort_order, spot_id))


def delete_spot(spot_id: int) -> None:
    """删除景点；不存在抛 404，存在子表关联抛 409 并带各项计数。"""
    if not exists(spot_id):
        raise BizError(404, "景点不存在")
    # 先统计 4 张子表，绝不让外键异常直接变 500
    table_map = (
        ("guides", "guide_text"),
        ("favorites", "favorite"),
        ("checkins", "checkin"),
        ("chats", "chat_log"),
    )
    counts = {
        key: int(fetch_value(f"SELECT COUNT(*) FROM {table} WHERE spot_id = %s", (spot_id,), default=0))
        for key, table in table_map
    }
    if sum(counts.values()) > 0:
        raise BizError(409, "景点存在关联数据，请先清理关联记录", data=counts)
    execute("DELETE FROM scenic_spot WHERE id = %s", (spot_id,))
