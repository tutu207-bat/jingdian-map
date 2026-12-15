"""管理端用户与打卡接口：用户启停、打卡筛选列表、CSV 导出。

分层位置：api 层，实际地址 /api/admin/...
依赖方向：api → auth / repositories / csvutil / response / utils。
关键约束：
- 全部挂 @admin_required；未登录 401；
- 用户列表/打卡列表的 device_id 在 repository 已脱敏；
- 导出复用列表筛选条件、不分页，带 BOM 与公式注入防护；
- 日期参数简单校验 YYYY-MM-DD，非法 400。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..csvutil import build_csv_response
from ..errors import BizError
from ..repositories import checkins, users
from ..response import ok, page_data
from ..utils import json_body, require_fields
from .spots import parse_int

admin_users_bp = Blueprint("admin_users", __name__)

EXPORT_HEADERS = [
    "打卡ID", "昵称", "设备号", "景点", "纬度", "经度", "距离(米)", "半径(米)", "打卡时间"
]


def _parse_date(raw: str | None, field: str) -> str:
    """校验 YYYY-MM-DD；空值返回空串，非法抛 400。"""
    value = (raw or "").strip()
    if not value:
        return ""
    parts = value.split("-")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "日期格式须为 YYYY-MM-DD"}])
    _year, month, day = (int(p) for p in parts)
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "日期不合法"}])
    return value


def _checkin_filters() -> dict:
    """从查询串解析打卡筛选条件，列表与导出共用。"""
    return {
        "spot_id": parse_int(request.args.get("spot_id"), "spot_id", None, min_val=1, max_val=1000000),
        "start_date": _parse_date(request.args.get("start_date"), "start_date"),
        "end_date": _parse_date(request.args.get("end_date"), "end_date"),
        "keyword": (request.args.get("keyword") or "").strip(),
    }


# ---------- 用户管理 ----------

@admin_users_bp.get("/admin/users")
@admin_required
def user_list():
    """GET /api/admin/users：用户分页列表，device_id 脱敏，支持 keyword/status 筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    status = parse_int(request.args.get("status"), "status", None, min_val=0, max_val=1)
    items, total = users.list_users(
        page=page,
        page_size=page_size,
        keyword=(request.args.get("keyword") or "").strip(),
        status=status,
    )
    return ok(page_data(items, page, page_size, total))


@admin_users_bp.patch("/admin/users/<int:user_id>/status")
@admin_required
def user_status(user_id: int):
    """PATCH /api/admin/users/{id}/status：启停用户，body {status:0|1}。"""
    data = json_body()
    require_fields(data, ["status"])
    try:
        status = int(data["status"])
    except (TypeError, ValueError) as exc:
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "必须是 0 或 1"}]) from exc
    if status not in (0, 1):
        raise BizError(400, "参数错误", errors=[{"field": "status", "message": "必须是 0 或 1"}])
    users.set_status(user_id, status)
    return ok({"id": user_id, "status": status})


# ---------- 打卡管理 ----------

@admin_users_bp.get("/admin/checkins")
@admin_required
def checkin_list():
    """GET /api/admin/checkins：打卡分页列表，支持 spot_id/日期/keyword 筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100)
    items, total = checkins.list_admin(page=page, page_size=page_size, **_checkin_filters())
    return ok(page_data(items, page, page_size, total))


@admin_users_bp.get("/admin/checkins/export")
@admin_required
def checkin_export():
    """GET /api/admin/checkins/export：复用筛选、不分页，导出带 BOM 的 CSV。"""
    rows = checkins.export_rows(**_checkin_filters())
    return build_csv_response(EXPORT_HEADERS, rows, "checkins.csv")
