"""chat_log 表查询与写入：AI 问答行为日志，供管理端复核与差评标注。

分层位置：repository 层。
依赖方向：api → 本模块 → db / errors / utils。
关键约束：
- 行为日志、无唯一键：一次对话一条日志，先 create 拿 log_id 再在流结束时 update；
- 失败也留痕：error_msg 脱敏摘要（最长 500），绝不带上游密钥或完整堆栈；
- 关联 user 表时 device_id 对外脱敏；列表筛选条件与详情共用一套字段映射。
"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time, mask_device_id

PROVIDER_DEFAULT = "openai-compatible"


def create_log(
    *,
    user_id: int,
    conversation_id: str,
    question: str,
    spot_id: int | None = None,
    provider: str = PROVIDER_DEFAULT,
    model: str = "",
    answer: str = "",
    error_msg: str = "",
) -> int:
    """新建一条问答日志并返回 id；开流前先落库，done/error 帧再回填答案。"""
    return insert(
        "INSERT INTO chat_log "
        "(user_id, spot_id, conversation_id, question, answer, provider, model, error_msg) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (user_id, spot_id, conversation_id, question, answer, provider, model, error_msg[:500]),
    )


def finish_log(log_id: int, *, answer: str, error_msg: str = "") -> None:
    """流结束时回填答案；异常断开则把脱敏错误摘要写进 error_msg。"""
    execute(
        "UPDATE chat_log SET answer = %s, error_msg = %s WHERE id = %s",
        (answer, error_msg[:500], log_id),
    )


def mark_bad(log_id: int, is_bad: bool) -> dict | None:
    """标注/取消差评；不存在返回 None（由 api 层转 404）。"""
    rows = execute("UPDATE chat_log SET is_bad = %s WHERE id = %s", (1 if is_bad else 0, log_id))
    if rows == 0:
        return None
    return get_by_id(log_id)


def _build_where(*, spot_id: int | None, is_bad: bool | None, keyword: str) -> tuple[str, list]:
    """管理端日志筛选：景点、差评标记、问题/答案/昵称/设备号关键词。"""
    clauses: list[str] = []
    params: list = []
    if spot_id is not None:
        clauses.append("c.spot_id = %s")
        params.append(spot_id)
    if is_bad is not None:
        clauses.append("c.is_bad = %s")
        params.append(1 if is_bad else 0)
    if keyword:
        clauses.append(
            "(c.question LIKE %s OR c.answer LIKE %s OR u.nickname LIKE %s OR u.device_id LIKE %s)"
        )
        like = f"%{keyword}%"
        params.extend([like, like, like, like])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


_JOIN = (
    "FROM chat_log c "
    "LEFT JOIN scenic_spot s ON c.spot_id = s.id "
    "LEFT JOIN `user` u ON c.user_id = u.id"
)


def list_admin(
    *, page: int, page_size: int, spot_id: int | None = None,
    is_bad: bool | None = None, keyword: str = "",
) -> tuple[list[dict], int]:
    """管理端分页列表：带景点名与用户脱敏设备号，按时间倒序。"""
    where_sql, params = _build_where(spot_id=spot_id, is_bad=is_bad, keyword=keyword)
    total = int(fetch_value(f"SELECT COUNT(*) {_JOIN} {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT c.id, c.spot_id, c.conversation_id, c.question, c.answer, c.provider, "
        f"c.model, c.is_bad, c.error_msg, c.create_time, s.name AS spot_name, "
        f"u.nickname, u.device_id {_JOIN} {where_sql} "
        "ORDER BY c.create_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def get_by_id(log_id: int) -> dict | None:
    """详情：含 provider / model / error_msg（管理端复核用）；不存在返回 None。"""
    row = fetch_one(
        f"SELECT c.*, s.name AS spot_name, u.nickname, u.device_id "
        f"{_JOIN} WHERE c.id = %s",
        (log_id,),
    )
    return _row(row) if row else None


def _row(row: dict) -> dict:
    """数据库行 → 接口字段；device_id 脱敏，时间统一格式。"""
    data = {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "conversation_id": row["conversation_id"],
        "question": row["question"],
        "answer": row["answer"],
        "provider": row["provider"],
        "model": row["model"],
        "is_bad": bool(row["is_bad"]),
        "error_msg": row["error_msg"],
        "create_time": fmt_time(row["create_time"]),
    }
    if "spot_name" in row:
        data["spot_name"] = row["spot_name"]
    if "nickname" in row:
        data["nickname"] = row["nickname"]
    if "device_id" in row:
        data["device_id"] = mask_device_id(row["device_id"])
    return data
