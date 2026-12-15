"""地理计算：Haversine 球面距离，供 GPS 打卡判定使用。

分层位置：基础设施层的纯函数，被 repository / api 调用。
依赖方向：只依赖标准库 math，不导入任何业务模块。
关键约束：
- 参数顺序是 (lat1, lng1, lat2, lng2)，**纬度在前、经度在后**。
  这与 CSV 里的 lng,lat（经度在前）相反，是最容易踩的坑（labs/run.py 02 有对比）。
- 返回整数米，四舍五入；坐标经调用方转 float 后传入。
"""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6371000.0


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """计算两点球面距离，返回四舍五入的整数米。

    纬度在前：lat1/lng1 是起点，lat2/lng2 是终点，均为十进制度。
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(EARTH_RADIUS_M * c)
