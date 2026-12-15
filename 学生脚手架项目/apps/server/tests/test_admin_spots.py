"""管理端景点与讲解词接口测试：鉴权、参数校验、业务冲突、上传四道关。

使用 create_app().test_client()，写操作会改动库中数据，测试自带清理（try/finally）。
"""

from __future__ import annotations

import io

from app import create_app

app = create_app()
client = app.test_client()

LOGIN = {"username": "admin", "password": "Admin@123456"}


def token_header() -> dict:
    """登录拿 token。"""
    resp = client.post("/api/admin/login", json=LOGIN)
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.get_json()['data']['token']}"}


def test_admin_spots_requires_token():
    """管理端景点列表未登录 401。"""
    resp = client.get("/api/admin/spots")
    assert resp.status_code == 401


def test_admin_spots_bad_status():
    """非法 status 参数 400。"""
    resp = client.get("/api/admin/spots?status=9", headers=token_header())
    assert resp.status_code == 400


def test_create_update_delete_spot():
    """新增→更新→上下架→排序→删除完整链路，测试后清理。"""
    headers = token_header()
    payload = {
        "name": "pytest临时景点", "category": "测试", "district": "测试区",
        "lng": 118.5, "lat": 24.8, "summary": "pytest 临时数据",
        "status": 0, "sort_order": 99,
    }
    created = client.post("/api/admin/spots", json=payload, headers=headers)
    assert created.status_code == 200
    spot_id = created.get_json()["data"]["id"]
    try:
        # 重名 409
        dupe = client.post("/api/admin/spots", json=payload, headers=headers)
        assert dupe.status_code == 409

        # 更新
        payload["summary"] = "pytest 更新后"
        updated = client.put(f"/api/admin/spots/{spot_id}", json=payload, headers=headers)
        assert updated.status_code == 200

        # 上下架
        status = client.patch(
            f"/api/admin/spots/{spot_id}/status", json={"status": 1}, headers=headers
        )
        assert status.status_code == 200 and status.get_json()["data"]["status"] == 1

        # 排序
        sort = client.patch(
            f"/api/admin/spots/{spot_id}/sort", json={"sort_order": 50}, headers=headers
        )
        assert sort.status_code == 200 and sort.get_json()["data"]["sort_order"] == 50
    finally:
        client.delete(f"/api/admin/spots/{spot_id}", headers=headers)


def test_delete_spot_with_guides_conflict():
    """删除有讲解词的景点返回 409 且带计数。"""
    resp = client.delete("/api/admin/spots/1", headers=token_header())
    assert resp.status_code == 409
    assert resp.get_json()["data"]["guides"] > 0


def test_admin_guides_crud():
    """新增→更新→删除讲解词；引用不存在景点 404。"""
    headers = token_header()
    payload = {
        "spot_id": 1, "title": "pytest临时讲解", "content": "pytest 内容", "source": "pytest",
    }
    created = client.post("/api/admin/guides", json=payload, headers=headers)
    assert created.status_code == 200
    guide_id = created.get_json()["data"]["id"]
    try:
        bad = client.post(
            "/api/admin/guides",
            json={**payload, "spot_id": 999999},
            headers=headers,
        )
        assert bad.status_code == 404
        updated = client.put(f"/api/admin/guides/{guide_id}", json=payload, headers=headers)
        assert updated.status_code == 200
    finally:
        client.delete(f"/api/admin/guides/{guide_id}", headers=headers)


def test_upload_validation():
    """上传四道关：伪造文件 415、空文件 400、非法扩展名 415。"""
    headers = token_header()
    fake = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b"not an image"), "fake.png")},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert fake.status_code == 415

    empty = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b""), "empty.png")},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert empty.status_code == 400

    bad_ext = client.post(
        "/api/admin/upload",
        data={"file": (io.BytesIO(b"x"), "bad.txt")},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 415
