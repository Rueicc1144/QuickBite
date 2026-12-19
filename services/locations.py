"""常用外勤地點（示範用）。

座標為概略位置，只用來計算示範的步行時間；之後可改成使用者自行新增的地點。
預設地點選在三家示範店家都在 1.5 公里內的位置，讓 demo 主線每個情境都看得到。
"""
LOCATIONS = [
    {"id": "loc_demo", "name": "示範位置（新興・苓雅一帶）", "lat": 22.6215, "lng": 120.3070},
    {"id": "loc_xinxing", "name": "新興區（中山一路一帶）", "lat": 22.6310, "lng": 120.3020},
    {"id": "loc_lingya", "name": "苓雅區（四維路一帶）", "lat": 22.6180, "lng": 120.3140},
]
DEFAULT_LOCATION_ID = "loc_demo"


def get_location(loc_id: str | None) -> dict:
    for loc in LOCATIONS:
        if loc["id"] == loc_id:
            return loc
    return LOCATIONS[0]


GPS_ID = "loc_gps"


def resolve_location(loc_id: str | None, gps: dict | None = None) -> dict:
    """使用者目前選的地點。選「目前定位」但還沒取得位置時，座標為 None（畫面顯示 ⑳ 定位未開啟）。"""
    if loc_id == GPS_ID:
        if gps and gps.get("lat") is not None and gps.get("lng") is not None:
            return {"id": GPS_ID, "name": "目前定位", "lat": float(gps["lat"]), "lng": float(gps["lng"])}
        return {"id": GPS_ID, "name": "尚未取得", "lat": None, "lng": None}
    return get_location(loc_id)
