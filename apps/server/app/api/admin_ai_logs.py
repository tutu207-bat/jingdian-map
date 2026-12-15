"""管理端问答日志接口：分页列表、详情、差评标注。

分层位置：api 层；路由前缀由应用工厂加 /api。
依赖方向：api → repositories.chat_logs / auth / errors / response / utils。
关键约束：
- 全部挂 admin_required（Bearer 管理员），与景点/用户管理一致；
- 查询参数非法 400，查无结果 200 空列表；标差评的记录不存在返回 404；
- is_bad 用 query 的 0|1 解析成 bool|None（None=不过滤）。
"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import chat_logs
from ..response import ok, page_data
from ..utils import json_body

admin_ai_logs_bp = Blueprint("admin_ai_logs", __name__)


def _parse_int(raw: str | None, field: str, default: int | None, *, lo: int, hi: int) -> int | None:
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise BizError(400, "参数错误", errors=[{"field": field, "message": "必须是整数"}]) from exc
    if not (lo <= value <= hi):
        raise BizError(400, "参数错误", errors=[{"field": field, "message": f"须在 {lo}—{hi} 之间"}])
    return value


@admin_ai_logs_bp.get("/admin/ai-logs")
@admin_required
def list_logs():
    """GET /api/admin/ai-logs：分页列表，支持 spot_id / is_bad / keyword 筛选。"""
    page = _parse_int(request.args.get("page"), "page", 1, lo=1, hi=10000)
    page_size = _parse_int(request.args.get("page_size"), "page_size", 10, lo=1, hi=100)
    is_bad_raw = _parse_int(request.args.get("is_bad"), "is_bad", None, lo=0, hi=1)
    is_bad = None if is_bad_raw is None else bool(is_bad_raw)
    items, total = chat_logs.list_admin(
        page=page,
        page_size=page_size,
        spot_id=_parse_int(request.args.get("spot_id"), "spot_id", None, lo=1, hi=10**12),
        is_bad=is_bad,
        keyword=(request.args.get("keyword") or "").strip(),
    )
    return ok(page_data(items, page, page_size, total))


@admin_ai_logs_bp.get("/admin/ai-logs/<int:log_id>")
@admin_required
def get_log(log_id: int):
    """GET /api/admin/ai-logs/{id}：详情含 provider / model / error_msg；不存在 404。"""
    row = chat_logs.get_by_id(log_id)
    if not row:
        raise BizError(404, "问答记录不存在")
    return ok(row)


@admin_ai_logs_bp.patch("/admin/ai-logs/<int:log_id>/bad")
@admin_required
def mark_bad(log_id: int):
    """PATCH /api/admin/ai-logs/{id}/bad：标注/取消差评，body {is_bad: bool}。"""
    data = json_body()
    if "is_bad" not in data:
        raise BizError(400, "参数错误", errors=[{"field": "is_bad", "message": "不能为空"}])
    value = data["is_bad"]
    if not isinstance(value, bool):
        raise BizError(400, "参数错误", errors=[{"field": "is_bad", "message": "必须是布尔值"}])
    row = chat_logs.mark_bad(log_id, value)
    if not row:
        raise BizError(404, "问答记录不存在")
    return ok(row)
