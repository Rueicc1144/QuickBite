"""預算、過敏原三態與嚴格模式、飲食目標篩選（system-design 4-2、4-3）。

畫面一律說「依標註結果過濾」，不說「保證安全」。
空結果只回傳原因碼與放寬建議，不自動修改使用者設定。
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import pandas as pd

from . import catalog as cat
from .ranking import sort_items
from .walking import haversine_m, walking_minutes

GOALS = ("減脂", "增肌", "不限")
DEFAULT_BUDGET = 200
DEFAULT_KCAL_CAP = 600        # 減脂每餐熱量上限【假設】
DEFAULT_PROTEIN_MIN = 25      # 增肌每餐蛋白質下限【假設】
DEFAULT_RADIUS_M = 1500       # 搜尋半徑【假設】

# 排除原因（每道餐點只記第一個不符合的原因）
R_NEARBY = "nearby"            # 半徑外
R_CLOSED = "closed"            # 合作店家暫停接單，或餐點下架、今日售完
R_BUDGET = "budget"            # 超出預算
R_ALLERGEN = "allergen"        # 含有使用者排除的過敏原
R_UNCONFIRMED = "unconfirmed"  # 嚴格模式下過敏原未確認
R_NUTRITION = "nutrition"      # 選了目標但營養未標示
R_GOAL = "goal"                # 不符合飲食目標的營養條件

# 空結果原因碼（system-design 4-2）
NO_NEARBY = "NO_NEARBY"
ALL_CLOSED = "ALL_CLOSED"
NO_BUDGET_MATCH = "NO_BUDGET_MATCH"
NO_ALLERGEN_SAFE = "NO_ALLERGEN_SAFE"
NO_GOAL_MATCH = "NO_GOAL_MATCH"


@dataclass(frozen=True)
class Prefs:
    allergens: tuple[str, ...] = ()       # 使用者排除的過敏原 key，例如 ("crustacean",)
    strict: bool = False                  # 過敏原嚴格模式
    budget: int = DEFAULT_BUDGET
    goal: str = "不限"
    kcal_cap: int = DEFAULT_KCAL_CAP
    protein_min: int = DEFAULT_PROTEIN_MIN
    show_unlabeled: bool = False          # 選了目標時，是否展開「營養未標示」的餐點
    radius_m: int = DEFAULT_RADIUS_M
    sort: str = "推薦"
    include_real: bool = False            # 是否列出真實店家（僅供參考）；預設只列示範資料
    favorites: tuple[str, ...] = ()       # 收藏的店家
    favorites_only: bool = False          # 只看收藏店家

    @classmethod
    def from_dict(cls, d: dict | None) -> "Prefs":
        d = d or {}
        allergens = tuple(a for a in d.get("allergens", []) if a in cat.ALLERGEN_LABEL)
        goal = d.get("goal", "不限")
        return cls(
            allergens=allergens,
            strict=bool(d.get("strict", False)),
            budget=int(d.get("budget", DEFAULT_BUDGET)),
            goal=goal if goal in GOALS else "不限",
            kcal_cap=int(d.get("kcal_cap", DEFAULT_KCAL_CAP)),
            protein_min=int(d.get("protein_min", DEFAULT_PROTEIN_MIN)),
            show_unlabeled=bool(d.get("show_unlabeled", False)),
            radius_m=int(d.get("radius_m", DEFAULT_RADIUS_M)),
            sort=d.get("sort", "推薦"),
            include_real=bool(d.get("include_real", False)),
            favorites=tuple(d.get("favorites") or ()),
            favorites_only=bool(d.get("favorites_only", False)),
        )


@dataclass
class FilterResult:
    items: list[dict] = field(default_factory=list)
    excluded: dict[str, int] = field(default_factory=dict)
    reason: str | None = None

    @property
    def hidden_unconfirmed(self) -> int:
        """首頁「已隱藏 [M] 份（過敏原或營養未確認）」的 M。"""
        return self.excluded.get(R_UNCONFIRMED, 0) + self.excluded.get(R_NUTRITION, 0)


def allergen_badges(dish: dict, allergens: tuple[str, ...]) -> list[tuple[str, str]]:
    """使用者排除的每一項過敏原在這道餐點上的標籤：(kind, text)，kind 為 ok／warn／bad。

    文字與符號並用，不只靠顏色傳達。「未確認」不能顯示成安全。
    """
    out = []
    for key in allergens:
        label = cat.ALLERGEN_LABEL[key]
        state = dish[f"allergen_{key}"]
        if state == cat.FREE:
            out.append(("ok", f"✓ 不含{label}"))
        elif state == cat.CONTAINS:
            out.append(("bad", f"⚠ 含有{label}"))
        else:
            out.append(("warn", f"？ {label}未確認"))
    return out


def classify(dish: dict, prefs: Prefs) -> str | None:
    """回傳第一個排除原因；保留則回傳 None。dish 需已含 distance_m。"""
    dist = dish.get("distance_m")
    if dist is not None and dist > prefs.radius_m:
        return R_NEARBY
    if not dish.get("available", True) or dish.get("sold_out", False):
        return R_CLOSED
    if dish.get("is_partner") and not dish.get("accepting", True):
        return R_CLOSED
    if dish["price_twd"] > prefs.budget:
        return R_BUDGET
    states = [dish[f"allergen_{a}"] for a in prefs.allergens]
    if cat.CONTAINS in states:
        return R_ALLERGEN                   # 含有：任何模式都排除
    if prefs.strict and cat.UNKNOWN in states:
        return R_UNCONFIRMED                # 未確認：嚴格模式排除
    if prefs.goal != "不限":
        if not dish["has_nutrition"]:
            return None if prefs.show_unlabeled else R_NUTRITION
        if prefs.goal == "減脂" and dish["kcal"] > prefs.kcal_cap:
            return R_GOAL
        if prefs.goal == "增肌" and dish["protein_g"] < prefs.protein_min:
            return R_GOAL
    return None


def _empty_reason(excluded: dict[str, int], total: int) -> str:
    """依過濾順序，找出「把最後一份餐點刷掉」的那一關。"""
    remaining = total
    for reason, code in ((R_NEARBY, NO_NEARBY), (R_CLOSED, ALL_CLOSED), (R_BUDGET, NO_BUDGET_MATCH),
                         (R_ALLERGEN, NO_ALLERGEN_SAFE), (R_UNCONFIRMED, NO_ALLERGEN_SAFE),
                         (R_NUTRITION, NO_GOAL_MATCH), (R_GOAL, NO_GOAL_MATCH)):
        remaining -= excluded.get(reason, 0)
        if remaining <= 0:
            return code
    return NO_GOAL_MATCH


def annotate(df: pd.DataFrame, location: dict | None) -> list[dict]:
    """每道餐點加上距離與步行時間。"""
    lat = (location or {}).get("lat")
    lng = (location or {}).get("lng")
    rows = []
    for d in df.to_dict("records"):
        dist = haversine_m(lat, lng, d.get("lat"), d.get("lng")) if lat is not None else None
        d["distance_m"] = dist
        d["walk_min"] = walking_minutes(dist)
        rows.append(d)
    return rows


def list_dishes(prefs: Prefs, location: dict | None, df: pd.DataFrame | None = None) -> FilterResult:
    """首頁餐點列表：過濾、排序，並回傳被排除的數量與原因。"""
    if df is None:
        df = cat.dishes_with_store()
    if not prefs.include_real:
        # 以示範資料為主：真實資料缺營養、過敏原與座標，只在使用者開啟時當對照列出
        df = df[df["is_demo"]]
    if prefs.favorites_only:
        df = df[df["store_id"].isin(prefs.favorites)]
    if "suspended" in df.columns:
        # 平台暫停合作的店家：顧客端完全不顯示（也不算在「已隱藏」裡）
        df = df[~df["suspended"].fillna(False).astype(bool)]
    rows = annotate(df, location)
    kept, excluded = [], {}
    for d in rows:
        reason = classify(d, prefs)
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        d["badges"] = allergen_badges(d, prefs.allergens)
        d["nutrition_unlabeled"] = not d["has_nutrition"]
        kept.append(d)
    result = FilterResult(items=sort_items(kept, prefs.sort, prefs.goal), excluded=excluded)
    if not kept:
        result.reason = _empty_reason(excluded, len(rows))
    return result


def count_with(prefs: Prefs, location: dict | None, **changes) -> int:
    """試算放寬條件後的份數（只試算，不修改設定）。"""
    return len(list_dishes(replace(prefs, **changes), location).items)
