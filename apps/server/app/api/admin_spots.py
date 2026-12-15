"""管理端景点与讲解词接口：增删改、上下架、排序、图片上传。

分层位置：api 层；路由前缀由应用工厂加 /api，实际地址 /api/admin/...
依赖方向：api → auth / repositories.spots / repositories.guides / uploads / utils / errors / response。
关键约束：
- 除登录外全部挂 @admin_required；未登录统一 401。
- 写操作先校验必填字段（400），业务冲突（重名/关联）由 repository 抛 409。
- 上传走 uploads.py 的四道关；讲解词引用不存在景点返回 404。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import guides, spots
from ..response import ok, page_data
from ..uploads import save_uploaded_image
from ..utils import json_body, require_fields
from .spots import parse_int

admin_spots_bp = Blueprint("admin_spots", __name__)

SPOT_REQUIRED = ["name", "category", "district", "lng", "lat", "summary"]


@admin_spots_bp.get("/admin/spots")
@admin_required
def admin_list():
    """GET /api/admin/spots：管理端景点列表，含下架，支持 status 筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    status = parse_int(request.args.get("status"), "status", None, min_val=0, max_val=1)
    recommend = parse_int(request.args.get("recommend"), "recommend", None, min_val=0, max_val=1)
    items, total = spots.list_spots(
        page=page,
        page_size=page_size,
        keyword=(request.args.get("keyword") or "").strip(),
        district=(request.args.get("district") or "").strip(),
        category=(request.args.get("category") or "").strip(),
        recommend=recommend,
        status=status,
        published_only=False,
    )
    return ok(page_data(items, page, page_size, total))


@admin_spots_bp.post("/admin/spots")
@admin_required
def create():
    """POST /api/admin/spots：新增景点，返回 {id}；重名 409。"""
    data = json_body()
    require_fields(data, SPOT_REQUIRED)
    spot_id = spots.create_spot(data)
    return ok({"id": spot_id})


@admin_spots_bp.put("/admin/spots/<int:spot_id>")
@admin_required
def update(spot_id: int):
    """PUT /api/admin/spots/{id}：整体更新景点；不存在 404，重名 409。"""
    data = json_body()
    require_fields(data, SPOT_REQUIRED)
    spots.update_spot(spot_id, data)
    return ok({"id": spot_id})


@admin_spots_bp.delete("/admin/spots/<int:spot_id>")
@admin_required
def delete(spot_id: int):
    """DELETE /api/admin/spots/{id}：删除景点；有关联记录 409 并带计数。"""
    spots.delete_spot(spot_id)
    return ok({"deleted": True})


@admin_spots_bp.patch("/admin/spots/<int:spot_id>/status")
@admin_required
def patch_status(spot_id: int):
    """PATCH /api/admin/spots/{id}/status：上下架，body {status:0|1}。"""
    data = json_body()
    require_fields(data, ["status"])
    try:
        status = int(data["status"])
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "必须是 0 或 1"}]) from exc
    if status not in (0, 1):
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "必须是 0 或 1"}])
    spots.set_status(spot_id, status)
    return ok({"id": spot_id, "status": status})


@admin_spots_bp.patch("/admin/spots/<int:spot_id>/sort")
@admin_required
def patch_sort(spot_id: int):
    """PATCH /api/admin/spots/{id}/sort：改排序，body {sort_order:int}。"""
    data = json_body()
    require_fields(data, ["sort_order"])
    try:
        sort_order = int(data["sort_order"])
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "sort_order", "message": "必须是整数"}]) from exc
    spots.set_sort(spot_id, sort_order)
    return ok({"id": spot_id, "sort_order": sort_order})


@admin_spots_bp.post("/admin/upload")
@admin_required
def upload():
    """POST /api/admin/upload：上传图片，返回 {url, filename, size}。"""
    return ok(save_uploaded_image(request.files.get("file")))


# ---------- 讲解词管理 ----------

@admin_spots_bp.get("/admin/guides")
@admin_required
def guide_list():
    """GET /api/admin/guides：讲解词列表，附 spot_name，支持 spot_id/keyword 筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    spot_id = parse_int(request.args.get("spot_id"), "spot_id", None, min_val=1, max_val=1000000)
    items, total = guides.list_guides_admin(
        page=page,
        page_size=page_size,
        spot_id=spot_id,
        keyword=(request.args.get("keyword") or "").strip(),
    )
    return ok(page_data(items, page, page_size, total))


@admin_spots_bp.post("/admin/guides")
@admin_required
def guide_create():
    """POST /api/admin/guides：新增讲解词；引用不存在景点 404。"""
    data = json_body()
    require_fields(data, ["spot_id", "title", "content", "source"])
    guide_id = guides.create_guide(data)
    return ok({"id": guide_id})


@admin_spots_bp.put("/admin/guides/<int:guide_id>")
@admin_required
def guide_update(guide_id: int):
    """PUT /api/admin/guides/{id}：更新讲解词；不存在 404。"""
    data = json_body()
    require_fields(data, ["spot_id", "title", "content", "source"])
    guides.update_guide(guide_id, data)
    return ok({"id": guide_id})


@admin_spots_bp.delete("/admin/guides/<int:guide_id>")
@admin_required
def guide_delete(guide_id: int):
    """DELETE /api/admin/guides/{id}：删除讲解词；不存在 404。"""
    guides.delete_guide(guide_id)
    return ok({"deleted": True})
