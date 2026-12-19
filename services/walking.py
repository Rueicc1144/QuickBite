"""步行時間（system-design 4-4）。

步行時間（分）= ceil(haversine 直線距離（公尺）× 1.25 ÷ 80)
店家沒有座標時回傳 None，畫面不顯示步行時間，排序時排在最後。
"""
from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000
DETOUR_FACTOR = 1.25  # 直線距離換算實際路程
WALK_SPEED_M_PER_MIN = 80


def _is_missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def haversine_m(lat1, lng1, lat2, lng2) -> float | None:
    """兩點直線距離（公尺）。任一座標缺值時回傳 None。"""
    if any(_is_missing(v) for v in (lat1, lng1, lat2, lng2)):
        return None
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def walking_minutes(distance_m: float | None) -> int | None:
    """直線距離（公尺）換算步行分鐘，無條件進位到整分鐘。"""
    if _is_missing(distance_m):
        return None
    return math.ceil(distance_m * DETOUR_FACTOR / WALK_SPEED_M_PER_MIN)
