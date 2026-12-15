"""favorite 表查询与写入：收藏幂等，供 /api/favorites 使用。

分层位置：repository 层。
依赖方向：api → 本模块 → db / errors / utils。
关键约束：
- 表已有 UNIQUE(user_id, spot_id)，用 INSERT IGNORE 保证重复收藏库内仅 1 行；
- DELETE 删 0 行也算成功（取消收藏幂等）；
- 写入前校验景点存在且已上架，引用不存在/下架抛 404。
"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value
from ..errors import BizError
from ..utils import fmt_time


def _spot_available(spot_id: int) -> bool:
    return fetch_one("SELECT id FROM scenic_spot WHERE id = %s AND status = 1", (spot_id,)) is not None


def list_favorites(user_id: int, *, page: int, page_size: int) -> tuple[list[dict], int]:
    """我的收藏分页列表，JOIN 景点带出名称/封面/地区；下架景点一并列出（历史收藏）。"""
    join_sql = "FROM favorite f LEFT JOIN scenic_spot s ON f.spot_id = s.id"
    where_sql = "WHERE f.user_id = %s"
    total = int(fetch_value(f"SELECT COUNT(*) {join_sql} {where_sql}", (user_id,), default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT s.id AS spot_id, s.name AS spot_name, s.image, s.district, "
        f"s.summary, s.status, f.create_time {join_sql} {where_sql} "
        "ORDER BY f.id DESC LIMIT %s OFFSET %s",
        [user_id, page_size, offset],
    )
    items = [
        {
            "spot_id": row["spot_id"],
            "spot_name": row["spot_name"],
            "image": row["image"],
            "district": row["district"],
            "summary": row["summary"],
            "status": row["status"],
            "create_time": fmt_time(row["create_time"]),
        }
        for row in rows
    ]
    return items, total


def is_favorited(user_id: int, spot_id: int) -> bool:
    return fetch_one(
        "SELECT id FROM favorite WHERE user_id = %s AND spot_id = %s LIMIT 1",
        (user_id, spot_id),
    ) is not None


def add(user_id: int, spot_id: int) -> bool:
    """收藏；重复收藏靠唯一键 INSERT IGNORE 吞掉，库内始终 1 行。

    返回是否发生了实际新增（true=新收藏，false=本来就收藏了）。
    """
    if not _spot_available(spot_id):
        raise BizError(404, "景点不存在或已下架")
    affected = execute(
        "INSERT IGNORE INTO favorite (user_id, spot_id) VALUES (%s, %s)",
        (user_id, spot_id),
    )
    return affected > 0


def remove(user_id: int, spot_id: int) -> bool:
    """取消收藏；删 0 行也算成功。返回是否实际删除了一行。"""
    affected = execute(
        "DELETE FROM favorite WHERE user_id = %s AND spot_id = %s",
        (user_id, spot_id),
    )
    return affected > 0
