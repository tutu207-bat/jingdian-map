"""任务四管理端问答日志测试：列表筛选、详情、标差评、鉴权。

用真实 create_app().test_client()，管理员登录拿 token；造一条测试日志，
结束清理 chat_log / user，不污染景点数据。
"""

from __future__ import annotations

import uuid

from app import create_app
from app.db import connect
from app.repositories import chat_logs, users

app = create_app()
client = app.test_client()


def admin_headers() -> dict:
    resp = client.post(
        "/api/admin/login", json={"username": "admin", "password": "Admin@123456"}
    )
    return {"Authorization": f"Bearer {resp.get_json()['data']['token']}"}


def make_log(headers: dict) -> tuple[str, int]:
    """造一条归属测试设备的日志，返回 (device_id, log_id)。"""
    device_id = str(uuid.uuid4())
    client.get("/api/ai/welcome", headers={"X-Device-Id": device_id})  # 建号
    with app.app_context():
        uid = users.get_by_device(device_id)["id"]
        log_id = chat_logs.create_log(
            user_id=uid,
            conversation_id=str(uuid.uuid4()),
            question="测试问题",
            spot_id=1,
            answer="测试回答",
            provider="openai-compatible",
            model="fake-model",
        )
    return device_id, log_id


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


def test_admin_logs_requires_auth():
    assert client.get("/api/admin/ai-logs").status_code == 401


def test_admin_logs_list_detail_and_bad():
    headers = admin_headers()
    device_id, log_id = make_log(headers)
    try:
        resp = client.get("/api/admin/ai-logs?page=1&page_size=10", headers=headers)
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["total"] >= 1
        row = next(r for r in data["list"] if r["id"] == log_id)
        assert row["question"] == "测试问题"
        assert row["spot_name"] == "洛阳桥"
        assert row["device_id"] != "" and "****" in row["device_id"]  # 脱敏

        # 详情含 provider / model / error_msg
        detail = client.get(f"/api/admin/ai-logs/{log_id}", headers=headers).get_json()["data"]
        assert detail["provider"] == "openai-compatible"
        assert detail["model"] == "fake-model"
        assert "error_msg" in detail

        # 标差评 + 差评筛选
        bad = client.patch(
            f"/api/admin/ai-logs/{log_id}/bad", headers=headers, json={"is_bad": True}
        )
        assert bad.status_code == 200
        assert bad.get_json()["data"]["is_bad"] is True
        bad_list = client.get("/api/admin/ai-logs?is_bad=1", headers=headers).get_json()["data"]
        assert any(r["id"] == log_id for r in bad_list["list"])

        # 取消差评
        good = client.patch(
            f"/api/admin/ai-logs/{log_id}/bad", headers=headers, json={"is_bad": False}
        )
        assert good.get_json()["data"]["is_bad"] is False

        # 不存在 404、参数错误 400
        assert client.get("/api/admin/ai-logs/999999", headers=headers).status_code == 404
        assert client.patch(
            "/api/admin/ai-logs/999999/bad", headers=headers, json={"is_bad": True}
        ).status_code == 404
        assert client.patch(
            f"/api/admin/ai-logs/{log_id}/bad", headers=headers, json={"is_bad": "yes"}
        ).status_code == 400
        assert client.get("/api/admin/ai-logs?is_bad=9", headers=headers).status_code == 400
    finally:
        cleanup(device_id)
