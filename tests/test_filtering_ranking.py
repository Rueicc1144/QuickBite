"""食安關鍵案例與 demo 情境（system-design 第 11 章）。"""
import pytest

from services import catalog as cat
from services.filtering import (NO_BUDGET_MATCH, NO_NEARBY, R_ALLERGEN, R_BUDGET, R_NUTRITION,
                                R_UNCONFIRMED, Prefs, count_with, list_dishes)
from services.locations import get_location
from services.ranking import sort_items

LOC = get_location("loc_demo")
XIAOYE = dict(allergens=("crustacean",), budget=200, goal="減脂")


def ids(result):
    return [d["dish_id"] for d in result.items]


@pytest.mark.parametrize("strict", [False, True])
def test_contains_never_shown(strict):
    # 1. 排除甲殼類時，「含有」的餐點任何情況都不得出現
    for goal in ("減脂", "增肌", "不限"):
        r = list_dishes(Prefs(allergens=("crustacean",), strict=strict, goal=goal,
                              budget=9999, show_unlabeled=True), LOC)
        assert all(d["allergen_crustacean"] != cat.CONTAINS for d in r.items)
    assert "MD04" not in ids(list_dishes(Prefs(**XIAOYE), LOC))     # 蝦過敏被擋


def test_strict_hides_unknown():
    # 2. 嚴格模式開啟時，「未確認」的餐點不得出現
    r = list_dishes(Prefs(**XIAOYE, strict=True), LOC)
    assert all(d["allergen_crustacean"] == cat.FREE for d in r.items)
    assert "MD05" not in ids(r)
    assert r.excluded[R_UNCONFIRMED] > 0


def test_non_strict_unknown_shows_warning_not_safe():
    # 3. 嚴格模式關閉時，「未確認」必須顯示警示，不能顯示成「不含」
    r = list_dishes(Prefs(allergens=("crustacean",), goal="不限", budget=200), LOC)
    md05 = next(d for d in r.items if d["dish_id"] == "MD05")
    assert md05["badges"] == [("warn", "？ 甲殼類未確認")]
    for d in r.items:
        if d["allergen_crustacean"] == cat.UNKNOWN:
            assert not any(k == "ok" for k, _ in d["badges"])


def test_changing_allergens_takes_effect_immediately():
    # 4. 改變過敏原設定後，下一次列表立即生效
    before = ids(list_dishes(Prefs(goal="不限", budget=300), LOC))
    after = ids(list_dishes(Prefs(allergens=("fish",), goal="不限", budget=300), LOC))
    assert "MD02" in before and "MD02" not in after


def test_budget_excludes_over_budget():
    r = list_dishes(Prefs(**XIAOYE), LOC)
    assert "MD06" not in ids(r)
    assert r.excluded[R_BUDGET] >= 1
    assert all(d["price_twd"] <= 200 for d in r.items)


def test_recommend_order_for_fat_loss():
    # 預算內低卡高蛋白推薦：MD01、MD03、MD02（嚴格模式）
    r = list_dishes(Prefs(**XIAOYE, strict=True), LOC)
    # 蛋白質÷熱量：MD03 0.094 > MD01 0.093 > MD02 0.079（合作店家優先）
    assert ids(r)[:3] == ["MD03", "MD01", "MD02"]
    partner = [d for d in r.items if d["is_partner"]]
    ratios = [d["protein_g"] / d["kcal"] for d in partner]
    assert ratios == sorted(ratios, reverse=True)


@pytest.mark.parametrize("goal", ["減脂", "增肌", "不限"])
def test_recommend_puts_partner_first(goal):
    r = list_dishes(Prefs(goal=goal, budget=9999, show_unlabeled=True, include_real=True), LOC)
    labeled = [d for d in r.items if not d["nutrition_unlabeled"]] if goal != "不限" else r.items
    flags = [not d["is_partner"] for d in labeled]
    assert flags == sorted(flags)
    assert any(flags) and not all(flags)


def test_other_sorts_ignore_partner():
    items = list_dishes(Prefs(goal="不限", budget=300), LOC).items
    by_price = sort_items(items, "價格")
    assert [d["price_twd"] for d in by_price] == sorted(d["price_twd"] for d in items)


def test_muscle_gain_top_is_high_protein():
    r = list_dishes(Prefs(goal="增肌", budget=200), LOC)
    assert ids(r)[0] == "MD17"                                    # 52 g 蛋白質


def test_unlabeled_nutrition_hidden_when_goal_set():
    r = list_dishes(Prefs(**XIAOYE), LOC)
    assert "MD07" not in ids(r)
    assert r.excluded[R_NUTRITION] >= 1
    assert r.hidden_unconfirmed == r.excluded.get(R_UNCONFIRMED, 0) + r.excluded[R_NUTRITION]
    shown = list_dishes(Prefs(**XIAOYE, show_unlabeled=True), LOC)
    md07 = next(d for d in shown.items if d["dish_id"] == "MD07")
    assert md07["nutrition_unlabeled"]
    flags = [d["nutrition_unlabeled"] for d in shown.items]
    assert flags == sorted(flags)                       # 營養未標示排在有標示的後面
    # 不限目標時仍顯示並標「營養未標示」
    assert "MD07" in ids(list_dishes(Prefs(goal="不限"), LOC))


def test_cross_contact_does_not_exclude():
    r = list_dishes(Prefs(**XIAOYE, strict=True), LOC)
    assert "MD02" in ids(r)
    assert cat.get_dish("MD02")["cross_contact"].startswith("有")


def test_real_stores_hidden_by_default():
    r = list_dishes(Prefs(goal="不限", budget=9999), LOC)
    assert r.items and all(d["is_demo"] for d in r.items)
    assert r.hidden_unconfirmed == 0                              # 不算在「已隱藏」裡


def test_non_partner_and_real_stores_listed_when_included():
    r = list_dishes(Prefs(goal="不限", budget=300, include_real=True), LOC)
    by_id = {d["dish_id"]: d for d in r.items}
    assert not by_id["MD08"]["is_partner"] and not by_id["MD09"]["is_partner"]
    real = [d for d in r.items if not d["is_demo"]]
    assert real and all(d["walk_min"] is not None for d in real)  # 已補概略座標
    assert all(not d["is_partner"] for d in real)                 # 真實店家仍不是合作店家


def test_radius_excludes_far_stores():
    far = {"lat": 22.70, "lng": 120.30}
    r = list_dishes(Prefs(goal="不限", budget=9999, include_real=True), far)
    assert r.items == [] and r.reason == NO_NEARBY


def test_all_stores_have_coordinates():
    stores, _ = cat.catalog()
    assert stores["lat"].notna().all() and stores["lng"].notna().all()


def test_empty_reason_codes_and_suggestion_does_not_change_prefs():
    p = Prefs(**{**XIAOYE, "budget": 100}, strict=True)
    r = list_dishes(p, LOC)
    assert r.items == [] and r.reason == NO_BUDGET_MATCH
    assert count_with(p, LOC, budget=250) > 0
    assert p.budget == 100                                       # 只試算，不修改設定

    r2 = list_dishes(Prefs(goal="不限"), {"lat": 23.5, "lng": 121.0})
    assert r2.reason == NO_NEARBY


def test_sort_options():
    items = list_dishes(Prefs(goal="不限", budget=300), LOC).items
    by_price = sort_items(items, "價格")
    assert [d["price_twd"] for d in by_price] == sorted(d["price_twd"] for d in items)
    by_walk = sort_items(items, "步行時間")
    walks = [d["walk_min"] for d in by_walk]
    known = [w for w in walks if w is not None]
    assert known == sorted(known) and walks[len(known):] == [None] * (len(walks) - len(known))
    muscle = [d for d in list_dishes(Prefs(goal="增肌", budget=300), LOC).items if d["is_partner"]]
    assert [d["protein_g"] for d in muscle] == sorted((d["protein_g"] for d in muscle), reverse=True)


def test_prefs_from_dict_ignores_unknown_values():
    p = Prefs.from_dict({"allergens": ["crustacean", "bogus"], "goal": "亂填", "budget": "250"})
    assert p.allergens == ("crustacean",) and p.goal == "不限" and p.budget == 250


def test_new_demo_scenarios():
    loose = ids(list_dishes(Prefs(**XIAOYE), LOC))
    strict = ids(list_dishes(Prefs(**XIAOYE, strict=True), LOC))
    for blocked in ("MD12", "MD21", "MD27"):                 # 含甲殼類：任何模式都不出現
        assert blocked not in loose and blocked not in strict
    for unknown in ("MD16", "MD26"):                         # 甲殼類未確認：嚴格模式才隱藏
        assert unknown in loose and unknown not in strict
    for over_kcal in ("MD15", "MD17", "MD18", "MD19"):       # 熱量超過減脂上限
        assert over_kcal not in loose
    assert "MD14" in strict                                  # 交叉接觸不參與排除
    assert "MD22" not in loose                               # 營養未標示，選目標時預設隱藏


def test_favorites_only():
    p = Prefs(goal="不限", budget=999, favorites=("M01",), favorites_only=True)
    r = list_dishes(p, LOC)
    assert r.items and all(d["store_id"] == "M01" for d in r.items)
    assert list_dishes(Prefs(goal="不限", budget=999, favorites_only=True), LOC).items == []
    assert len(list_dishes(Prefs(goal="不限", budget=999, favorites=("M01",)), LOC).items) > len(r.items)


def test_sorts_lead_with_different_stores():
    # 示範資料：最近的店（D 店 M04，步行 7 分）不是評分最高的店（F 店 M06，★4.7）
    first = {s: list_dishes(Prefs(**XIAOYE, sort=s), LOC).items[0]["store_id"]
             for s in ("推薦", "價格", "步行時間", "評分")}
    assert first["步行時間"] == "M04" and first["評分"] == "M06"
    assert first["推薦"] not in (first["步行時間"], first["評分"])     # 減脂：依蛋白質÷熱量


def test_sort_description():
    from components.ui import sort_description
    assert "步行時間" in sort_description("推薦", "不限")
    assert "蛋白質÷熱量" in sort_description("推薦", "減脂")
    assert sort_description("評分", "減脂") == "依店家評分高到低"
