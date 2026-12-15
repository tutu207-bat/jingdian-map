"""景点接口：公开列表/详情/讲解词 + 工作台统计。

分层位置：api 层；路由前缀由应用工厂加 /api。
依赖方向：api → repositories.spots / auth / errors / response / utils。
关键约束：
- 公开的 GET /api/spots 只看上架景点（status=1），下架或不存在返回 404。
- 查询参数非法统一 400，errors 带 field 让前端能定位。
- 查无匹配结果返回 200 + list: []，不是 404。
- 详情的 is_favorite 按可选 X-Device-Id 查收藏：无头或非法头时保持 False（公开读不放宽）。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import UUID_RE
from ..errors import BizError
from ..repositories import favorites, spots, users
from ..response import ok, page_data

spots_bp = Blueprint("spots", __name__)


def parse_int(
    raw: str | None, field: str, default: int | None, *, min_val: int, max_val: int
) -> int | None:
    """把查询参数解析成整数并校验范围；空值取默认，非法抛 BizError(400)。"""
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是整数"}]) from exc
    if not (min_val <= value <= max_val):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"须在 {min_val}—{max_val} 之间"}],
        )
    return value


@spots_bp.get("/spots")
def public_list():
    """GET /api/spots：公开景点列表，只看上架，支持分页与筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    recommend = parse_int(request.args.get("recommend"), "recommend", None, min_val=0, max_val=1)
    items, total = spots.list_spots(
        page=page,
        page_size=page_size,
        keyword=(request.args.get("keyword") or "").strip(),
        district=(request.args.get("district") or "").strip(),
        category=(request.args.get("category") or "").strip(),
        recommend=recommend,
        published_only=True,
    )
    return ok(page_data(items, page, page_size, total))


@spots_bp.get("/spots/<int:spot_id>")
def public_detail(spot_id: int):
    """GET /api/spots/{id}：景点详情，附讲解词列表与 is_favorite。

    下架或不存在的景点返回 404。is_favorite 在任务三接入 X-Device-Id 前恒为 False。
    """
    spot = spots.get_by_id(spot_id, published_only=True)
    if not spot:
        raise BizError(404, "景点不存在或已下架")
    guides, _ = spots.list_guides(spot_id, page=1, page_size=100)
    detail = dict(spot)
    detail["guides"] = guides
    # 可选设备头：合法 UUID 且用户存在才查收藏；无头/非法头按未收藏处理，不影响公开访问
    device_id = (request.headers.get("X-Device-Id") or "").strip()
    is_favorite = False
    if UUID_RE.match(device_id):
        user = users.get_by_device(device_id.lower())
        if user:
            is_favorite = favorites.is_favorited(user["id"], spot_id)
    detail["is_favorite"] = is_favorite
    return ok(detail)


@spots_bp.get("/spots/<int:spot_id>/guides")
def public_guides(spot_id: int):
    """GET /api/spots/{id}/guides：上架景点的讲解词分页；无讲解词返回 200 空列表。"""
    spot = spots.get_by_id(spot_id, published_only=True)
    if not spot:
        raise BizError(404, "景点不存在或已下架")
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    items, total = spots.list_guides(spot_id, page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))


@spots_bp.get("/stats")
def stats():
    """GET /api/stats：工作台统计数据（景点总数/上架/推荐、讲解词总数）。"""
    return ok(spots.stats())
