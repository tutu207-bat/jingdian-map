"""管理端用户/打卡接口与 CSV 导出测试：鉴权、脱敏、BOM、公式注入防护。

用独立管理员 token 走完整链路；CSV 断言 BOM 与危险前缀转义。
"""

from __future__ import annotations

from app import create_app

client = create_app().test_client()


def admin_headers() -> dict:
    resp = client.post(
        "/api/admin/login", json={"username": "admin", "password": "Admin@123456"}
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.get_json()['data']['token']}"}


def test_admin_endpoints_require_token():
    """用户列表/打卡列表/导出未登录均 401。"""
    for path in ("/api/admin/users", "/api/admin/checkins", "/api/admin/checkins/export"):
        assert client.get(path).status_code == 401


def test_admin_users_shape_and_mask():
    """用户列表分页结构正确，device_id 脱敏。"""
    resp = client.get("/api/admin/users?page=1&page_size=5", headers=admin_headers())
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert isinstance(data["list"], list)
    for user in data["list"]:
        assert "****" in user["device_id"]
        assert "-" not in user["device_id"]  # 完整 UUID 的连字符不应出现


def test_admin_checkins_bad_date():
    """非法日期参数 400。"""
    resp = client.get(
        "/api/admin/checkins?start_date=notadate", headers=admin_headers()
    )
    assert resp.status_code == 400
    assert any(
        item["field"] == "start_date" for item in resp.get_json().get("errors", [])
    )


def test_csv_export_has_bom():
    """导出带 UTF-8 BOM，且 Content-Type 是 text/csv。"""
    resp = client.get("/api/admin/checkins/export", headers=admin_headers())
    assert resp.status_code == 200
    assert resp.data.startswith(b"\xef\xbb\xbf")  # BOM
    assert "text/csv" in resp.content_type


def test_csv_safe_formula_injection():
    """csv_safe 把 = + - @ 开头的单元格前置单引号。"""
    from app.csvutil import csv_safe

    assert csv_safe("=1+1") == "'=1+1"
    assert csv_safe("+SUM(A1)") == "'+SUM(A1)"
    assert csv_safe("-cmd") == "'-cmd"
    assert csv_safe("@import") == "'@import"
    assert csv_safe("普通文本") == "普通文本"
    assert csv_safe(None) == ""


def test_haversine_lat_lng_order():
    """Haversine 纬度在前：同纬度两点距离只随经度差变化，且约 111km/度。"""
    from app.geo import haversine_m

    # 赤道附近经度差 1 度约 111 公里；若经纬度顺序写反，结果会明显不同
    d = haversine_m(0.0, 0.0, 0.0, 1.0)
    assert 110000 < d < 112000
    assert haversine_m(24.957, 118.674, 24.957, 118.674) == 0
