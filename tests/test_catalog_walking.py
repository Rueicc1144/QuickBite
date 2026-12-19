import math

from services import catalog as cat
from services.walking import haversine_m, walking_minutes


def test_real_and_demo_merged_with_is_demo():
    stores, dishes = cat.catalog()
    assert len(stores) == 19 and len(dishes) == 63           # 11+8 店、33+30 道
    assert set(stores[stores.is_demo].index) == {f"M0{i}" for i in range(1, 9)}
    assert set(dishes[dishes.is_demo].index) == {f"MD{i:02d}" for i in range(1, 31)}
    assert not dishes.loc["D01", "is_demo"]


def test_allergen_values_only_tri_state():
    _, dishes = cat.catalog()
    for key in cat.ALLERGEN_KEYS:
        assert set(dishes[f"allergen_{key}"]) <= cat.TRI_STATE


def test_demo_csv_allergens_are_written_as_tri_state():
    # 示範資料的 CSV 原始值就必須是三態（不靠載入時的容錯）
    raw = cat._read(cat.DATA_DIR / "demo_dishes.csv")
    for key in cat.ALLERGEN_KEYS:
        assert set(raw[f"allergen_{key}"]) <= cat.TRI_STATE, key


def test_demo_stores_within_default_radius():
    from services.locations import get_location
    from services.walking import haversine_m
    loc = get_location("loc_demo")
    stores, _ = cat.catalog()
    for s in stores[stores.is_demo].to_dict("records"):
        assert haversine_m(loc["lat"], loc["lng"], s["lat"], s["lng"]) <= 1500, s["store_id"]


def test_invalid_allergen_value_becomes_unknown():
    # 資料錯誤（例如曾出現的路徑字串）必須視為未確認而不是安全
    assert cat.normalize_allergen("/mnt/user-data/uploads/") == cat.UNKNOWN
    assert cat.normalize_allergen("") == cat.UNKNOWN
    assert cat.normalize_allergen(" 不含 ") == cat.FREE
    _, dishes = cat.catalog()
    assert dishes.loc["MD05", "allergen_crustacean"] == cat.UNKNOWN


def test_partner_flag_and_nutrition_flag():
    stores, dishes = cat.catalog()
    assert set(stores[stores.is_partner].index) == {"M01", "M02", "M04", "M05", "M06", "M07"}
    assert not stores[~stores.is_demo].is_partner.any()       # 真實店家都不是合作店家
    assert dishes.has_nutrition.sum() == 10 + 28              # 真實 10 道（Woopen 5、Subway 5）、示範除 MD07、MD22 外 28 道
    assert not dishes.loc["MD07", "has_nutrition"] and not dishes.loc["MD22", "has_nutrition"]


def test_haversine_and_walking_minutes():
    d = haversine_m(22.6215, 120.3070, 22.6310, 120.3035)
    assert 1000 < d < 1150
    assert walking_minutes(d) == math.ceil(d * 1.25 / 80)
    assert walking_minutes(0) == 0
    assert walking_minutes(64) == 1          # 64×1.25/80 = 1.0
    assert walking_minutes(65) == 2          # 無條件進位


def test_missing_coordinates_give_none():
    assert haversine_m(22.6, 120.3, float("nan"), 120.3) is None
    assert haversine_m(None, 120.3, 22.6, 120.3) is None
    assert walking_minutes(None) is None
