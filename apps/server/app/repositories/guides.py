"""guide_text 表查询与写入：管理端讲解词 CRUD 统一收敛在这里。

分层位置：repository 层。
依赖方向：api → 本模块 → db / errors / utils。
关键约束：
- 讲解词无唯一键，新增不做重名判断（任务清单明确“无唯一键”）。
- spot_id 外键引用 scenic_spot，写入前校验景点存在，引用不存在抛 404。
- 管理端列表 JOIN scenic_spot 带出 spot_name，方便展示。
"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..errors import BizError
from ..utils import fmt_time


def _row(row: dict) -> dict:
    """把数据库行裁成接口字段。"""
    data = {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "title": row["title"],
        "content": row["content"],
        "source": row["source"],
        "sort_order": row["sort_order"],
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }
    if "spot_name" in row:
        data["spot_name"] = row["spot_name"]
    return data


def list_guides_admin(
    *, page: int, page_size: int, spot_id: int | None = None, keyword: str = ""
) -> tuple[list[dict], int]:
    """管理端讲解词分页列表，JOIN 景点带 spot_name；支持 spot_id 与 keyword 筛选。"""
    clauses: list[str] = []
    params: list = []
    if spot_id is not None:
        clauses.append("g.spot_id = %s")
        params.append(spot_id)
    if keyword:
        clauses.append("(g.title LIKE %s OR g.content LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    join_sql = "FROM guide_text g LEFT JOIN scenic_spot s ON g.spot_id = s.id"
    total = int(fetch_value(f"SELECT COUNT(*) {join_sql} {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT g.*, s.name AS spot_name {join_sql} {where_sql} "
        "ORDER BY g.sort_order ASC, g.id ASC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def _spot_exists(spot_id: int) -> bool:
    """景点是否存在；讲解词写入前校验外键。"""
    return fetch_one("SELECT id FROM scenic_spot WHERE id = %s", (spot_id,)) is not None


def _values(data: dict) -> list:
    """把讲解词 dict 规整成写库参数。"""
    try:
        return [
            int(data["spot_id"]),
            str(data["title"]).strip(),
            str(data["content"]).strip(),
            str(data["source"]).strip(),
            int(data.get("sort_order", 0)),
        ]
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id/sort_order", "message": "必须是整数"}]) from exc


def create_guide(data: dict) -> int:
    """新增讲解词；引用的景点不存在抛 404。"""
    spot_id = int(data["spot_id"])
    if not _spot_exists(spot_id):
        raise BizError(404, "引用的景点不存在")
    return insert(
        "INSERT INTO guide_text (spot_id, title, content, source, sort_order) "
        "VALUES (%s,%s,%s,%s,%s)",
        _values(data),
    )


def update_guide(guide_id: int, data: dict) -> None:
    """更新讲解词；不存在抛 404，引用景点不存在也抛 404。"""
    if not fetch_one("SELECT id FROM guide_text WHERE id = %s", (guide_id,)):
        raise BizError(404, "讲解词不存在")
    spot_id = int(data["spot_id"])
    if not _spot_exists(spot_id):
        raise BizError(404, "引用的景点不存在")
    execute(
        "UPDATE guide_text SET spot_id=%s, title=%s, content=%s, source=%s, sort_order=%s WHERE id=%s",
        [*_values(data), guide_id],
    )


def delete_guide(guide_id: int) -> None:
    """删除讲解词；不存在抛 404。"""
    if not fetch_one("SELECT id FROM guide_text WHERE id = %s", (guide_id,)):
        raise BizError(404, "讲解词不存在")
    execute("DELETE FROM guide_text WHERE id = %s", (guide_id,))
