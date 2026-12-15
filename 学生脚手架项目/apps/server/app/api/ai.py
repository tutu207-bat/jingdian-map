"""AI 导游接口：欢迎语（只读）+ 分块 SSE 对话。

分层位置：api 层；路由前缀由应用工厂加 /api。
依赖方向：api → ai_gateway / auth / ratelimit / repositories / errors / response / utils。
关键约束：
- 进入流式生成器之前完成全部校验：设备头 400、停用 403、空/超长问题 400、
  景点下架 404、未配三键 503、同设备限流 429；失败走统一 JSON 错误，不开流。
- 响应头 text/event-stream + no-cache + X-Accel-Buffering:no，逐帧 meta/delta/done/error。
- 先 create_log 拿 log_id，再吐字；正常结束、客户端断开、上游异常都回填日志。
- 上游流通过模块级 stream_fn 注入，默认走真实 HTTP，测试可替换为假流验证全链路。
"""

from __future__ import annotations

import uuid

from flask import Blueprint, Response, request, stream_with_context

from .. import ai_gateway
from ..auth import device_required
from ..config import settings
from ..errors import BizError
from ..ratelimit import ai_limiter
from ..repositories import chat_logs, spots
from ..response import ok
from ..utils import json_body

ai_bp = Blueprint("ai", __name__)

MAX_QUESTION_CHARS = 500
MAX_CONVERSATION_ID_CHARS = 64

# 可注入的上游流：默认真实 HTTP；测试里替换本变量即可注入假流，不改业务代码
stream_fn = ai_gateway.stream_upstream_llm


@ai_bp.get("/ai/welcome")
@device_required(write=False)  # 只读：停用设备也能看欢迎语（"挡写放读"）
def welcome():
    """GET /api/ai/welcome：欢迎语读代码默认值，不调大模型；带可选 spot_id。"""
    spot_id_raw = request.args.get("spot_id", "").strip()
    spot_id = None
    spot_name = None
    if spot_id_raw:
        try:
            spot_id = int(spot_id_raw)
        except ValueError as exc:
            raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]) from exc
        spot = spots.get_by_id(spot_id, published_only=True)
        if not spot:
            raise BizError(404, "景点不存在或已下架")
        spot_name = spot["name"]
    return ok(ai_gateway.welcome(spot_id=spot_id, spot_name=spot_name))


@ai_bp.post("/ai/chat")
@device_required(write=True)  # 写操作：停用设备 403
def chat():
    """POST /api/ai/chat：开流前全量校验，随后 SSE 流式吐字并落问答日志。"""
    from flask import g

    data = json_body()

    # 1) 问题：必填、非空白、不超长
    question = str(data.get("question") or "").strip()
    if not question:
        raise BizError(400, "参数错误", errors=[{"field": "question", "message": "不能为空"}])
    if len(question) > MAX_QUESTION_CHARS:
        raise BizError(400, "参数错误", errors=[{"field": "question", "message": f"最多 {MAX_QUESTION_CHARS} 字"}])

    # 2) 景点：可选；给了必须是上架景点，否则 404（防对下架内容作答）
    spot_id = None
    spot = None
    if data.get("spot_id") not in (None, ""):
        try:
            spot_id = int(data["spot_id"])
        except (TypeError, ValueError) as exc:
            raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]) from exc
        spot = spots.get_by_id(spot_id, published_only=True)
        if not spot:
            raise BizError(404, "景点不存在或已下架")

    # 3) 三键配置：缺任一键开流前就 503，不进生成器
    if not ai_gateway.configured():
        raise BizError(503, "大模型服务尚未配置，请联系管理员")

    # 4) 限流：同设备 10 次/分钟，超限 429；放最后，避免校验失败的提问也消耗配额
    user_id = g.user["id"]
    allowed, retry_after = ai_limiter.check(str(user_id))
    if not allowed:
        raise BizError(
            429,
            f"提问太频繁，请约 {max(1, int(retry_after))} 秒后再试",
            data={"retry_after": round(retry_after, 1)},
        )

    # 5) 会话 id：合法则用前端传的，否则新建一个；限定长度防日志被灌爆
    conv_id = str(data.get("conversation_id") or "").strip()
    if len(conv_id) > MAX_CONVERSATION_ID_CHARS or not conv_id:
        conv_id = str(uuid.uuid4())

    # 6) 组装提示词：景点资料 + 前 3 条讲解词 + 同会话最近 6 轮历史
    guides, _ = spots.list_guides(spot_id, page=1, page_size=3) if spot_id else ([], 0)
    spot_context = ai_gateway.build_spot_context(spot, guides)
    history = ai_gateway.load_recent_history(
        conversation_id=conv_id, current_question=question, limit_pairs=6
    )
    messages, _dropped = ai_gateway.build_messages(
        spot_context=spot_context, history=history, question=question
    )

    # 7) 开流前先落一条日志拿 log_id；随后所有结束路径都回填
    provider = "openai-compatible"
    model = settings.ai_model
    log_id = chat_logs.create_log(
        user_id=user_id,
        spot_id=spot_id,
        conversation_id=conv_id,
        question=question,
        provider=provider,
        model=model,
    )

    def generate():
        chunks: list[str] = []
        # meta 帧：前端据此建立会话、显示模型信息
        yield ai_gateway.sse_frame(
            "meta",
            {"conversation_id": conv_id, "provider": provider, "model": model, "spot_id": spot_id},
        )
        try:
            for piece in stream_fn(messages):
                chunks.append(piece)
                yield ai_gateway.sse_frame("delta", {"content": piece})
            answer = "".join(chunks)
            chat_logs.finish_log(log_id, answer=answer)
            # done 帧：日志已落库，前端可据此刷新"我的问答"
            yield ai_gateway.sse_frame(
                "done",
                {"log_id": log_id, "conversation_id": conv_id, "provider": provider, "model": model},
            )
        except GeneratorExit:
            # 用户点"停止"主动断开：保留已生成文本，按断开记一条错误摘要
            chat_logs.finish_log(log_id, answer="".join(chunks), error_msg="client disconnected")
            raise
        except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成 error 帧，不泄漏细节
            chat_logs.finish_log(
                log_id, answer="".join(chunks), error_msg=ai_gateway.sanitize_error(exc)
            )
            yield ai_gateway.sse_frame("error", {"code": 503, "message": "大模型服务暂时不可用"})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
