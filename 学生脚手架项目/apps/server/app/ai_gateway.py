"""AI 导游网关：欢迎语、景点上下文提示词、上游流式调用与 SSE 分帧。

分层位置：基础设施层，被 api/ai.py 调用；不感知 Flask 请求对象。
依赖方向：config / repositories.spots / errors，不反向导入 api。
关键约束：
- 提示词把用户输入放 user 角色，绝不拼进 system，防提示词注入；
- 超预算先成对丢最早历史、再截景点资料尾部，绝不截本轮提问；
- 上游流用标准库 urllib + read1() + 增量 UTF-8 解码，避免攒够 512 字节才吐字；
- 上游调用做成可注入（stream_fn 参数），默认走真实 HTTP，测试传假流即可验证全链路；
- 错误一律脱敏成通用文案，不把上游 URL / Key / 堆栈带进日志或响应。
"""

from __future__ import annotations

import codecs
import json
import urllib.error
import urllib.request
from collections.abc import Iterator

from .config import settings

# 到达上游的 SSE 数据帧前缀
DATA_PREFIX = "data:"

# 欢迎语：读代码默认值，不调用大模型（任务四判据）
SITE_NAME = "海丝智游·泉州"
DEFAULT_WELCOME = (
    "你好，我是你的 AI 导游。我可以讲解泉州景点背后的海丝故事、"
    "建筑技艺与历史人物——这些都能依据景区资料回答。关于实时票价、"
    "天气或周边商户等资料未收录的内容，我可能无法确认，请以官方公告为准。"
)
DEFAULT_SUGGESTED = [
    "洛阳桥为什么用“种蛎固基”？",
    "泉州有哪些宋元海运遗产？",
    "开元寺的东西塔有什么来历？",
]

# 系统提示词：限定角色与边界，明确"仅依据资料，库外问题不编造"
SYSTEM_TEMPLATE = (
    "你是“海丝智游·泉州”景区的 AI 导游，面向游客提供基于资料的讲解。\n"
    "规则：\n"
    "1. 只依据下方【景点资料】与对话历史作答；\n"
    "2. 资料未提及的内容（如今日实时票价、天气、周边餐馆住宿、任何商户推荐），"
    "必须明确回答“当前资料无法确认，请以景区官方公告为准”，绝不编造；\n"
    "3. 不编造具体价格、营业时间、联系方式；\n"
    "4. 回答简洁友好，优先用中文；\n\n"
    "【景点资料】\n{spot_context}"
)

# 字符预算：system + 历史 + 本轮问题总字符上限（教学默认值）
CONTEXT_BUDGET_CHARS = 2000


def welcome(*, spot_id: int | None = None, spot_name: str | None = None) -> dict:
    """欢迎语：完全读代码默认值，不调大模型；带景点时把名字带进提示问题。"""
    suggested = list(DEFAULT_SUGGESTED)
    if spot_name:
        suggested.insert(0, f"{spot_name}有什么值得看的？")
    return {
        "site_name": SITE_NAME,
        "welcome_text": DEFAULT_WELCOME,
        "spot_id": spot_id,
        "spot_name": spot_name,
        "suggested_questions": suggested[:5],
    }


def build_spot_context(spot: dict | None, guides: list[dict]) -> str:
    """把景点摘要/导语与前 3 条讲解词拼成注入资料；无景点时给通用说明。"""
    if not spot:
        return "用户未指定具体景点，请围绕泉州海丝文化做一般性介绍，同样不要编造具体数据。"
    parts = [f"景点：{spot.get('name', '')}"]
    if spot.get("district"):
        parts.append(f"所在地区：{spot['district']}")
    if spot.get("category"):
        parts.append(f"类别：{spot['category']}")
    # summary 是导语/摘要，description 是详细描述，都属资料范畴
    if spot.get("summary"):
        parts.append(f"简介：{spot['summary']}")
    if spot.get("description"):
        parts.append(f"详述：{spot['description']}")
    top_guides = [g for g in guides if g.get("content")][:3]
    if top_guides:
        parts.append("讲解词：")
        for g in top_guides:
            parts.append(f"- {g.get('title', '讲解')}：{g['content']}")
    return "\n".join(parts)


def _total_chars(messages: list[dict]) -> int:
    return sum(len(str(m.get("content", ""))) for m in messages)


def build_messages(
    *, spot_context: str, history: list[dict], question: str,
    budget: int = CONTEXT_BUDGET_CHARS,
) -> tuple[list[dict], int]:
    """组装发给大模型的 messages，返回 (messages, 丢弃的历史轮数)。

    裁剪顺序（与 labs/run.py 12 一致）：
    1. 超预算先成对丢最早历史（user+assistant 一对）；
    2. 仍超预算再截景点资料尾部（保留至少 40 字并加省略号）；
    3. 本轮提问永远不截。
    """
    system_msg = {"role": "system", "content": SYSTEM_TEMPLATE.format(spot_context=spot_context)}
    user_msg = {"role": "user", "content": question}
    kept = list(history)
    dropped_pairs = 0
    while kept and _total_chars([system_msg, *kept, user_msg]) > budget:
        kept = kept[2:]  # 成对丢弃最早一轮
        dropped_pairs += 1

    messages = [system_msg, *kept, user_msg]
    if _total_chars(messages) > budget:
        overflow = _total_chars(messages) - budget
        keep_chars = max(40, len(spot_context) - overflow - 3)
        trimmed = spot_context[:keep_chars] + "..."
        system_msg = {"role": "system", "content": SYSTEM_TEMPLATE.format(spot_context=trimmed)}
        messages = [system_msg, *kept, user_msg]
    return messages, dropped_pairs


def load_recent_history(
    *, conversation_id: str, current_question: str, limit_pairs: int = 6
) -> list[dict]:
    """从 chat_log 取同会话最近 N 轮历史（成对 user/assistant）。

    只取已完整结束（answer 非空、无 error）的记录；本轮刚 create 的空日志不计入。
    """
    from .db import fetch_all  # 局部导入：保持本模块可被无 Flask 上下文的纯逻辑测试导入

    rows = fetch_all(
        "SELECT question, answer FROM chat_log "
        "WHERE conversation_id = %s AND answer <> '' AND error_msg = '' "
        "ORDER BY id DESC LIMIT %s",
        (conversation_id, limit_pairs * 2),
    )
    pairs: list[dict] = []
    for row in reversed(rows):
        pairs.append({"role": "user", "content": row["question"]})
        pairs.append({"role": "assistant", "content": row["answer"]})
    return pairs


def sanitize_error(exc: BaseException) -> str:
    """把上游异常压成脱敏摘要：只留类型与 HTTP 码，绝不带 URL/Key/响应体。"""
    if isinstance(exc, urllib.error.HTTPError):
        return f"upstream_http_{exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return "upstream_network_error"
    name = type(exc).__name__
    return name[:120]


def sse_frame(event: str, payload: dict) -> str:
    """封一帧 SSE：event 行 + data 行 + 空行（空行是分帧关键，不能省）。"""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def configured() -> bool:
    """三键是否齐全（开流前校验用；缺任一键返回 503）。"""
    return bool(settings.ai_api_url and settings.ai_api_key and settings.ai_model)


def _iter_upstream_lines(text: str) -> Iterator[str | None]:
    """解析一段文本里的 SSE data 帧；yield 文本片段，遇到 [DONE] yield None 并停止。"""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith(DATA_PREFIX):
            continue
        data_str = line[len(DATA_PREFIX):].strip()
        if not data_str:
            continue
        if data_str == "[DONE]":
            yield None
            return
        try:
            obj = json.loads(data_str)
        except ValueError:
            continue
        choices = obj.get("choices") or []
        if not choices:
            continue
        piece = (choices[0].get("delta") or {}).get("content") or ""
        if piece:
            yield piece


def stream_upstream_llm(messages: list[dict], *, timeout: int = 60) -> Iterator[str]:
    """默认上游：向 OpenAI 兼容服务发流式请求，按到达顺序逐段产出文本。

    用 read1(512) + 增量解码：读到多少吐多少，不会攒够 512 字节才返回。
    """
    payload = json.dumps(
        {"model": settings.ai_model, "messages": messages, "stream": True},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        settings.ai_api_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.ai_api_key}",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    decoder = codecs.getincrementaldecoder("utf-8")()
    buf = ""
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            raw = resp.read1(512)
            if not raw:
                buf += decoder.decode(b"", final=True)
                for piece in _iter_upstream_lines(buf):
                    if piece is None:
                        return
                    yield piece
                break
            buf += decoder.decode(raw, final=False)
            if "\n" not in buf:
                continue
            head, buf = buf.rsplit("\n", 1)
            for piece in _iter_upstream_lines(head):
                if piece is None:
                    return
                yield piece
