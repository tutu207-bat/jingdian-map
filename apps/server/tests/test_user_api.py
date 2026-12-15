"""任务三接口测试：设备身份、收藏幂等、GPS 打卡、停用挡写放读、CSV 防护。

用真实的 create_app().test_client() 走完整链路；每个用例用独立 UUID 设备，
结束时清理该设备产生的 user/favorite/checkin 记录，不污染 CSV 导入的景点数据。
"""

from __future__ import annotations

import uuid

from app import create_app
from app.db import connect
from app.repositories import users

app = create_app()
client = app.test_client()


def user_id_of(device_id: str) -> int:
    """在 app context 内查用户 id（repository 依赖 flask.g）。"""
    with app.app_context():
        return users.get_by_device(device_id.lower())["id"]


def new_device() -> tuple[str, dict]:
    """创建一个测试设备，返回 (device_id, headers)。"""
    device_id = str(uuid.uuid4())
    return device_id, {"X-Device-Id": device_id}


def cleanup(device_id: str) -> None:
    """清理测试设备产生的所有记录。"""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM checkin WHERE user_id IN (SELECT id FROM `user` WHERE device_id=%s)",
                (device_id,),
            )
            cur.execute(
                "DELETE FROM favorite WHERE user_id IN (SELECT id FROM `user` WHERE device_id=%s)",
                (device_id,),
            )
            cur.execute("DELETE FROM `user` WHERE device_id=%s", (device_id,))
        conn.commit()
    finally:
        conn.close()


# ---------- 设备身份 ----------

def test_me_requires_valid_device():
    """缺头/非法头 400。"""
    assert client.get("/api/me").status_code == 400
    assert client.get("/api/me", headers={"X-Device-Id": "bad"}).status_code == 400


def test_me_auto_create_and_mask():
    """首次访问自动建用户，device_id 脱敏，不含完整 UUID。"""
    device_id, headers = new_device()
    try:
        resp = client.get("/api/me", headers=headers)
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert device_id not in str(data)  # 完整值不泄露
        assert "****" in data["device_id"]
        assert data["nickname"] == "海丝游客"
    finally:
        cleanup(device_id)


def test_me_update_ignores_status():
    """PUT /me 只改昵称，伪造 status 不生效。"""
    device_id, headers = new_device()
    try:
        resp = client.put(
            "/api/me", headers=headers, json={"nickname": "测试游客", "status": 0}
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["nickname"] == "测试游客"
        assert data["status"] == 1  # 伪造的 status 被忽略
    finally:
        cleanup(device_id)


# ---------- 收藏幂等 ----------

def test_favorite_idempotent():
    """重复收藏库内仅 1 行；取消也幂等。"""
    device_id, headers = new_device()
    try:
        first = client.post("/api/favorites", headers=headers, json={"spot_id": 1})
        second = client.post("/api/favorites", headers=headers, json={"spot_id": 1})
        assert first.status_code == second.status_code == 200
        uid = user_id_of(device_id)
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) AS n FROM favorite WHERE user_id=%s AND spot_id=1", (uid,)
                )
                assert cur.fetchone()["n"] == 1
        finally:
            conn.close()
        # 取消两次都成功
        assert client.delete("/api/favorites/1", headers=headers).status_code == 200
        assert client.delete("/api/favorites/1", headers=headers).status_code == 200
    finally:
        cleanup(device_id)


# ---------- GPS 打卡 ----------

def test_checkin_out_of_radius_400():
    """远离景点打卡返回 400，带距离与半径。"""
    device_id, headers = new_device()
    try:
        resp = client.post(
            "/api/checkins", headers=headers, json={"spot_id": 1, "lat": 39.9, "lng": 116.4, "distance": 1}
        )
        assert resp.status_code == 400
        body = resp.get_json()
        assert body["data"]["within_radius"] is False
        assert body["data"]["radius_m"] > 0
        assert body["data"]["distance_m"] > body["data"]["radius_m"]
        assert "距离" in body["message"] and "半径" in body["message"]
    finally:
        cleanup(device_id)


def test_checkin_near_spot_ok():
    """景点坐标附近打卡成功；前端伪造的 distance 被忽略，按后端实算落库。"""
    device_id, headers = new_device()
    try:
        resp = client.post(
            "/api/checkins",
            headers=headers,
            json={"spot_id": 1, "lat": 24.957, "lng": 118.674, "distance": 999999},
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["distance_m"] < 100  # 实算约几米，不是前端的 999999
        assert data["radius_m"] > 0
        # 我的打卡能看到这条
        mine = client.get("/api/checkins/mine", headers=headers).get_json()["data"]
        assert mine["total"] == 1
        assert mine["list"][0]["spot_name"]
    finally:
        cleanup(device_id)


# ---------- 停用挡写放读 ----------

def test_disabled_user_write_403_read_200():
    """停用用户写接口 403、读接口 200。"""
    device_id, headers = new_device()
    try:
        # 先访问一次触发自动建号
        assert client.get("/api/me", headers=headers).status_code == 200
        uid = user_id_of(device_id)
        with app.app_context():
            users.set_status(uid, 0)
        assert client.get("/api/me", headers=headers).status_code == 200  # 读照常
        assert client.post(
            "/api/favorites", headers=headers, json={"spot_id": 1}
        ).status_code == 403  # 收藏被挡
        assert client.post(
            "/api/checkins", headers=headers, json={"spot_id": 1, "lat": 24.957, "lng": 118.674}
        ).status_code == 403  # 打卡被挡
    finally:
        cleanup(device_id)
