"""checkin 表查询与写入：GPS 打卡行为日志，供用户端与管理端使用。

分层位置：repository 层。
依赖方向：api → 本模块 → db / geo / errors / utils / config。
关键约束：
- 行为日志表无唯一键，可多次打卡；只落库后端实算的 distance_m 与当时 radius_m；
- 景点经纬度在库里是 DECIMAL，读出转 float；距离用 geo.haversine_m（纬度在前）算；
- 管理端列表/导出共用同一份筛选条件，保证 total 与导出内容一致。
"""

from __future__ import annotations

from ..config import settings
from ..db import fetch_all, fetch_one, fetch_value, insert
from ..errors import BizError
from ..geo import haversine_m
from ..utils import fmt_time, mask_device_id


def _spot_coords(spot_id: int) -> dict | None:
    """查上架景点的经纬度；下架或不存在返回 None。"""
    return fetch_one(
        "SELECT id, name, lng, lat FROM scenic_spot WHERE id = %s AND status = 1",
        (spot_id,),
    )


def create(user_id: int, spot_id: int, lat: float, lng: float) -> dict:
    """打卡写入：后端实算距离并判半径，超限抛 400 带距离与半径。

    成功返回 {id, spot_id, distance_m, radius_m}。前端传来的距离一律忽略。
    """
    spot = _spot_coords(spot_id)
    if not spot:
        raise BizError(404, "景点不存在或已下架")
    # 纬度在前！CSV 是 lng,lat，这里是 lat,lng
    distance = haversine_m(lat, lng, float(spot["lat"]), float(spot["lng"]))
    radius = settings.checkin_radius_m
    if distance > radius:
        raise BizError(
            400,
            f"距离景点 {distance} 米，超出打卡半径 {radius} 米",
            data={"distance_m": distance, "radius_m": radius, "within_radius": False},
        )
    checkin_id = insert(
        "INSERT INTO checkin (user_id, spot_id, lat, lng, distance_m, radius_m) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (user_id, spot_id, lat, lng, distance, radius),
    )
    return {"id": checkin_id, "spot_id": spot_id, "distance_m": distance, "radius_m": radius}


def list_mine(user_id: int, *, page: int, page_size: int) -> tuple[list[dict], int]:
    """我的打卡分页，时间倒序，附 spot_name / distance_m / radius_m。"""
    join_sql = "FROM checkin c LEFT JOIN scenic_spot s ON c.spot_id = s.id"
    where_sql = "WHERE c.user_id = %s"
    total = int(fetch_value(f"SELECT COUNT(*) {join_sql} {where_sql}", (user_id,), default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT c.*, s.name AS spot_name {join_sql} {where_sql} "
        "ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [user_id, page_size, offset],
    )
    return [_row(row) for row in rows], total


def _build_where(
    *, spot_id: int | None, start_date: str, end_date: str, keyword: str
) -> tuple[str, list]:
    """管理端打卡筛选：景点、日期区间、用户昵称/设备号关键字。"""
    clauses: list[str] = []
    params: list = []
    if spot_id is not None:
        clauses.append("c.spot_id = %s")
        params.append(spot_id)
    if start_date:
        clauses.append("DATE(c.checkin_time) >= %s")
        params.append(start_date)
    if end_date:
        clauses.append("DATE(c.checkin_time) <= %s")
        params.append(end_date)
    if keyword:
        clauses.append("(u.nickname LIKE %s OR u.device_id LIKE %s OR s.name LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like, like])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _join_sql() -> str:
    return (
        "FROM checkin c "
        "LEFT JOIN scenic_spot s ON c.spot_id = s.id "
        "LEFT JOIN `user` u ON c.user_id = u.id"
    )


def list_admin(
    *, page: int, page_size: int, spot_id: int | None = None,
    start_date: str = "", end_date: str = "", keyword: str = "",
) -> tuple[list[dict], int]:
    """管理端打卡分页列表，带景点名与用户脱敏设备号。"""
    where_sql, params = _build_where(
        spot_id=spot_id, start_date=start_date, end_date=end_date, keyword=keyword
    )
    join_sql = _join_sql()
    total = int(fetch_value(f"SELECT COUNT(*) {join_sql} {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT c.*, s.name AS spot_name, u.nickname, u.device_id {join_sql} {where_sql} "
        "ORDER BY c.checkin_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def export_rows(
    *, spot_id: int | None = None, start_date: str = "", end_date: str = "", keyword: str = ""
) -> list[list]:
    """导出用：复用筛选条件、不分页，返回二维表数据（含脱敏设备号）。"""
    where_sql, params = _build_where(
        spot_id=spot_id, start_date=start_date, end_date=end_date, keyword=keyword
    )
    rows = fetch_all(
        f"SELECT c.id, u.nickname, u.device_id, s.name AS spot_name, "
        f"c.lat, c.lng, c.distance_m, c.radius_m, c.checkin_time "
        f"{_join_sql()} {where_sql} ORDER BY c.checkin_time DESC, c.id DESC",
        params,
    )
    return [
        [
            row["id"],
            row["nickname"],
            mask_device_id(row["device_id"]),
            row["spot_name"],
            float(row["lat"]),
            float(row["lng"]),
            row["distance_m"],
            row["radius_m"],
            fmt_time(row["checkin_time"]),
        ]
        for row in rows
    ]


def _row(row: dict) -> dict:
    """数据库行 → 接口字段；有 device_id 时脱敏。"""
    data = {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_m": row["distance_m"],
        "radius_m": row["radius_m"],
        "checkin_time": fmt_time(row["checkin_time"]),
    }
    if "spot_name" in row:
        data["spot_name"] = row["spot_name"]
    if "nickname" in row:
        data["nickname"] = row["nickname"]
    if "device_id" in row:
        data["device_id"] = mask_device_id(row["device_id"])
    return data
