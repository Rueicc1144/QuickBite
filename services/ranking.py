"""依飲食目標與排序面板排序（system-design 4-3）。

飲食目標只影響預設篩選與排序，不是診斷或醫療建議。
"""
from __future__ import annotations

import math

SORTS = ("推薦", "價格", "步行時間", "評分")
_INF = math.inf


def _num(v, default=_INF):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return default
    return v


def _walk(d):
    # 沒有座標的店家排在最後
    return _num(d.get("walk_min"))


def _rating_desc(d):
    # 沒有星等的店家排在最後
    return -_num(d.get("rating"), default=-_INF)


def _key_recommend(goal: str):
    """「推薦」排序時合作店家優先：只有合作店家能提前下單，最符合產品承諾。

    減脂、增肌時「營養未標示」仍排在最後（鍵的第一位），合作店家優先排在它之後。
    """
    inner = _key_recommend_inner(goal)

    def partner(d):
        return 0 if d.get("is_partner") else 1
    if goal in ("減脂", "增肌"):
        return lambda d: (inner(d)[0], partner(d), *inner(d)[1:])
    return lambda d: (partner(d), *inner(d))


def _key_recommend_inner(goal: str):
    if goal == "減脂":
        def key(d):
            if not d["has_nutrition"] or not d["kcal"]:
                return (1, 0, d["price_twd"], _walk(d))   # 營養未標示排在最後
            return (0, -(d["protein_g"] / d["kcal"]), d["price_twd"], _walk(d))
        return key
    if goal == "增肌":
        def key(d):
            if not d["has_nutrition"]:
                return (1, 0, _walk(d))
            return (0, -d["protein_g"], _walk(d))
        return key

    def key(d):  # 不限：步行時間近到遠，再看星等
        return (_walk(d), _rating_desc(d))
    return key


def sort_items(items: list[dict], sort: str = "推薦", goal: str = "不限") -> list[dict]:
    if sort == "價格":
        key = lambda d: (d["price_twd"], _walk(d))
    elif sort == "步行時間":
        key = lambda d: (_walk(d), d["price_twd"])
    elif sort == "評分":
        key = lambda d: (_rating_desc(d), _walk(d))
    else:
        key = _key_recommend(goal)
    return sorted(items, key=key)
