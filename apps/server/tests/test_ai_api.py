"""任务四接口测试：欢迎语、SSE 对话、开流前校验、限流、提示词裁剪、问答日志。

用真实 create_app().test_client() 走完整链路。三键缺失时 chat 应 503；
为验证 SSE 全链路，用 monkeypatch 临时注入假三键与假上游流，结束各自恢复。
每个用例用独立 UUID 设备，结束清理 chat_log / user，不污染景点数据。
"""

from __future__ import annotations

import json
import uuid

import pytest
from app import create_app, ratelimit
from app.ai_gateway import build_messages
from app.api import ai as ai_module
from app.config import settings
from app.db import connect

app = create_app()
client = app.test_client()


def new_device() -> tuple[str, dict]:
    device_id = str(uuid.uuid4())
    return device_id, {"X-Device-Id": device_id}


def cleanup(device_id: str) -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM chat_log WHERE user_id IN (SELECT id FROM `user` WHERE device_id=%s)",
                (device_id,),
            )
            cur.execute("DELETE FROM `user` WHERE device_id=%s", (device_id,))
        conn.commit()
    finally:
        conn.close()


def parse_frames(body: str) -> list[tuple[str, dict]]:
    """把 SSE 文本解析成 [(event, data), ...]。"""
    frames = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        event, data = "message", None
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if data is not None:
            frames.append((event, data))
    return frames


@pytest.fixture
def fake_llm(monkeypatch):
    """临时注入假三键与假流；测试结束恢复原值。

    settings 是 frozen dataclass，普通 setattr 会被拒绝，必须用 object.__setattr__；
    因此这里手动保存/恢复三键，stream_fn 是普通模块变量可交给 monkeypatch。
    """
    saved = (settings.ai_api_url, settings.ai_api_key, settings.ai_model)
    object.__setattr__(settings, "ai_api_url", "https://fake.invalid/v1/chat/completions")
    object.__setattr__(settings, "ai_api_key", "sk-fake-for-test")
    object.__setattr__(settings, "ai_model", "fake-model")
    pieces = ["泉州", "是宋元", "中国的", "世界海洋商贸中心"]

    def fake_stream(messages, **kwargs):
        yield from pieces

    monkeypatch.setattr(ai_module, "stream_fn", fake_stream)
    yield pieces
    # 恢复三键（monkeypatch 只负责 stream_fn）
    object.__setattr__(settings, "ai_api_url", saved[0])
    object.__setattr__(settings, "ai_api_key", saved[1])
    object.__setattr__(settings, "ai_model", saved[2])


# ---------- 欢迎语（只读，不调大模型） ----------

def test_welcome_reads_defaults_without_llm():
    device_id, headers = new_device()
    try:
        resp = client.get("/api/ai/welcome", headers=headers)
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["site_name"] == "海丝智游·泉州"
        assert data["welcome_text"]
        assert len(data["suggested_questions"]) >= 3
        assert data["spot_id"] is None
    finally:
        cleanup(device_id)


def test_welcome_with_spot_and_validation():
    device_id, headers = new_device()
    try:
        resp = client.get("/api/ai/welcome?spot_id=1", headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["data"]["spot_name"] == "洛阳桥"
        # 下架/不存在的景点 404
        assert client.get("/api/ai/welcome?spot_id=99999", headers=headers).status_code == 404
        # 缺设备头 400
        assert client.get("/api/ai/welcome").status_code == 400
        # spot_id 非整数 400
        assert client.get("/api/ai/welcome?spot_id=abc", headers=headers).status_code == 400
    finally:
        cleanup(device_id)


# ---------- 开流前校验（不开流，统一 JSON 错误） ----------

def test_chat_preflight_validation():
    device_id, headers = new_device()
    try:
        # 缺头 / 空问题 / 超长 / 不存在的景点
        assert client.post("/api/ai/chat", json={"question": "你好"}).status_code == 400
        assert client.post("/api/ai/chat", headers=headers, json={"question": "   "}).status_code == 400
        long_q = "问" * 501
        assert client.post("/api/ai/chat", headers=headers, json={"question": long_q}).status_code == 400
        assert client.post(
            "/api/ai/chat", headers=headers, json={"question": "你好", "spot_id": 99999}
        ).status_code == 404
        # 三键未配 → 503（本用例不注入 fake_llm fixture）
        assert client.post("/api/ai/chat", headers=headers, json={"question": "你好"}).status_code == 503
    finally:
        cleanup(device_id)


def test_chat_disabled_device_forbidden():
    """停用设备写（AI 对话）403，读欢迎语仍 200。"""
    from app.repositories import users

    device_id, headers = new_device()
    try:
        client.get("/api/ai/welcome", headers=headers)  # 触发建号
        with app.app_context():
            uid = users.get_by_device(device_id)["id"]
            users.set_status(uid, 0)
        assert client.post("/api/ai/chat", headers=headers, json={"question": "你好"}).status_code == 403
        assert client.get("/api/ai/welcome", headers=headers).status_code == 200
    finally:
        cleanup(device_id)


# ---------- SSE 全链路（注入假流） ----------

def test_chat_sse_stream_and_log(fake_llm):
    device_id, headers = new_device()
    ratelimit.ai_limiter.reset(device_id)
    try:
        resp = client.post(
            "/api/ai/chat",
            headers=headers,
            json={"question": "泉州是什么？", "spot_id": 1},
        )
        assert resp.status_code == 200
        assert resp.headers["Content-Type"].startswith("text/event-stream")
        frames = parse_frames(resp.get_data(as_text=True))
        events = [event for event, _ in frames]
        assert events[0] == "meta"
        assert events[-1] == "done"
        assert events.count("delta") == len(fake_llm)

        answer = "".join(data["content"] for event, data in frames if event == "delta")
        assert answer == "".join(fake_llm)

        meta = next(data for event, data in frames if event == "meta")
        done = next(data for event, data in frames if event == "done")
        assert meta["model"] == "fake-model"
        assert done["conversation_id"] == meta["conversation_id"]

        # done 之前日志已落库：用管理端接口读回，答案与模型都对
        from app.repositories import chat_logs

        with app.app_context():
            row = chat_logs.get_by_id(done["log_id"])
        assert row is not None
        assert row["answer"] == answer
        assert row["model"] == "fake-model"
        assert row["error_msg"] == ""
    finally:
        ratelimit.ai_limiter.reset(device_id)
        cleanup(device_id)


def test_rate_limit_ten_per_minute(fake_llm):
    device_id, headers = new_device()
    ratelimit.ai_limiter.reset(device_id)
    try:
        codes = []
        for i in range(11):
            resp = client.post("/api/ai/chat", headers=headers, json={"question": f"第{i + 1}问"})
            codes.append(resp.status_code)
            # 消费流，避免测试客户端上下文栈残留
            resp.get_data()
        assert codes[:10] == [200] * 10
        assert codes[10] == 429
        assert client.post(
            "/api/ai/chat", headers=headers, json={"question": "再问"}
        ).get_json()["code"] == 429
    finally:
        ratelimit.ai_limiter.reset(device_id)
        cleanup(device_id)


# ---------- 提示词裁剪（纯逻辑） ----------

def test_prompt_budget_keeps_history_pairs_and_question():
    history = [
        {"role": "user", "content": "问题一"},
        {"role": "assistant", "content": "回答一"},
        {"role": "user", "content": "问题二"},
        {"role": "assistant", "content": "回答二"},
    ]
    messages, dropped = build_messages(
        spot_context="景点资料" * 10, history=history, question="本轮问题", budget=120
    )
    assert messages[-1] == {"role": "user", "content": "本轮问题"}  # 本轮永不截
    assert messages[0]["role"] == "system"
    assert dropped >= 0
    # 历史必须成对（user 后跟 assistant）
    roles = [m["role"] for m in messages[1:-1]]
    for i in range(0, len(roles), 2):
        assert roles[i:i + 2] == ["user", "assistant"]
