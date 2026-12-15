"""用户端接口：/api/me、/api/favorites、/api/checkins。

分层位置：api 层；路由前缀由应用工厂加 /api。
依赖方向：api → auth / repositories / response / utils / errors。
关键约束：
- 全部挂 @device_required；write=True 的接口停用用户返 403，读接口照常 200；
- /api/me 只收 nickname/avatar，绝不收 status；
- 收藏/取消均幂等；打卡只收 spot_id/lat/lng，距离后端实算；
- 查询参数非法统一 400，查无结果 200 空列表。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import current_user, device_required
from ..errors import BizError
from ..repositories import checkins, favorites, users
from ..response import ok, page_data
from ..utils import json_body
from .spots import parse_int

user_api_bp = Blueprint("user_api", __name__)


# ---------- /api/me ----------

@user_api_bp.get("/me")
@device_required()
def me_get():
    """GET /api/me：读当前设备用户；停用也可读（write=False）。"""
    return ok(current_user())


@user_api_bp.put("/me")
@device_required(write=True)
def me_put():
    """PUT /api/me：改昵称/头像，忽略 status；停用用户 403。"""
    data = json_body()
    user_id = current_user()["id"]
    users.update_profile(user_id, data)
    return ok(users.get_by_id(user_id))


# ---------- /api/favorites ----------

@user_api_bp.get("/favorites")
@device_required()
def favorites_list():
    """GET /api/favorites：我的收藏分页；停用可读。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    items, total = favorites.list_favorites(current_user()["id"], page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))


@user_api_bp.get("/favorites/status")
@device_required()
def favorites_status():
    """GET /api/favorites/status?spot_id=：查询是否收藏某景点。"""
    spot_id = parse_int(request.args.get("spot_id"), "spot_id", None, min_val=1, max_val=1000000)
    if spot_id is None:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "不能为空"}])
    return ok({"spot_id": spot_id, "favorited": favorites.is_favorited(current_user()["id"], spot_id)})


@user_api_bp.post("/favorites")
@device_required(write=True)
def favorites_add():
    """POST /api/favorites：收藏 {spot_id}；重复收藏幂等，库内仅 1 行。"""
    data = json_body()
    spot_id = data.get("spot_id")
    if spot_id is None:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "不能为空"}])
    try:
        spot_id = int(spot_id)
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]) from exc
    favorites.add(current_user()["id"], spot_id)
    return ok({"spot_id": spot_id, "favorited": True})


@user_api_bp.delete("/favorites/<int:spot_id>")
@device_required(write=True)
def favorites_remove(spot_id: int):
    """DELETE /api/favorites/{spot_id}：取消收藏，删 0 行也成功。"""
    favorites.remove(current_user()["id"], spot_id)
    return ok({"spot_id": spot_id, "favorited": False})


# ---------- /api/checkins ----------

@user_api_bp.post("/checkins")
@device_required(write=True)
def checkins_create():
    """POST /api/checkins：打卡 {spot_id, lat, lng}；距离后端实算，超半径 400。"""
    data = json_body()
    for field in ("spot_id", "lat", "lng"):
        if data.get(field) is None:
            raise BizError(400, "参数错误", errors=[{"field": field, "message": "不能为空"}])
    try:
        spot_id = int(data["spot_id"])
        lat = float(data["lat"])
        lng = float(data["lng"])
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "spot_id/lat/lng", "message": "数值格式不正确"}]) from exc
    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        raise BizError(400, "参数错误", errors=[{"field": "lat/lng", "message": "坐标超出范围"}])
    result = checkins.create(current_user()["id"], spot_id, lat, lng)
    return ok(result)


@user_api_bp.get("/checkins/mine")
@device_required()
def checkins_mine():
    """GET /api/checkins/mine：我的打卡分页，时间倒序；停用可读。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    items, total = checkins.list_mine(current_user()["id"], page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))
