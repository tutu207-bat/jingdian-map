"""景点接口测试：参数校验、统一结构、详情与讲解词、不存在场景。

这些用例依赖库中已导入 CSV 数据（scenic_spot / guide_text 非空），
用真实的 create_app().test_client() 走完整请求链路。
"""

from __future__ import annotations

from app import create_app

client = create_app().test_client()


def test_public_spots_rejects_bad_page():
    """坏参数 page=abc 返回 400，errors 带字段名。"""
    resp = client.get("/api/spots?page=abc")
    assert resp.status_code == 400
    body = resp.get_json()
    assert body["code"] == 400
    assert any(item["field"] == "page" for item in body["errors"])


def test_public_spots_list_shape():
    """公开列表返回统一分页结构，且只含上架景点。"""
    resp = client.get("/api/spots?page=1&page_size=5")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    data = body["data"]
    assert isinstance(data["list"], list)
    assert data["page"] == 1 and data["page_size"] == 5
    assert data["total"] >= 0
    assert all(spot["status"] == 1 for spot in data["list"])


def test_public_spots_empty_result_is_200():
    """查无结果返回 200 + 空列表，不是 404。"""
    resp = client.get("/api/spots?keyword=绝对不存在的景点名xyz")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["code"] == 0
    assert body["data"]["list"] == []


def test_stats_shape():
    """工作台统计返回四个计数字段。"""
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    for key in ("spots", "published", "recommended", "guides"):
        assert isinstance(data[key], int)


def test_spot_detail_with_guides():
    """详情含讲解词列表与 is_favorite 字段。"""
    listed = client.get("/api/spots?page=1&page_size=1").get_json()["data"]["list"]
    assert listed, "库中应有上架景点（先运行 import_csv.py）"
    spot_id = listed[0]["id"]
    resp = client.get(f"/api/spots/{spot_id}")
    assert resp.status_code == 200
    detail = resp.get_json()["data"]
    assert detail["id"] == spot_id
    assert isinstance(detail["guides"], list)
    assert detail["is_favorite"] is False


def test_spot_detail_not_found():
    """不存在的景点返回 404。"""
    resp = client.get("/api/spots/999999")
    assert resp.status_code == 404
    assert resp.get_json()["code"] == 404


def test_guides_endpoint_shape():
    """讲解词接口返回统一分页结构。"""
    listed = client.get("/api/spots?page=1&page_size=1").get_json()["data"]["list"]
    assert listed, "库中应有上架景点"
    resp = client.get(f"/api/spots/{listed[0]['id']}/guides?page=1&page_size=5")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert isinstance(data["list"], list)
    assert data["page_size"] == 5
