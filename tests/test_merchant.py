from datetime import datetime

import pytest

from services import catalog as cat
from services.auth import AuthService
from services.filtering import ALL_CLOSED, Prefs, list_dishes
from services.locations import get_location
from services.merchant import MerchantService
from services.orders import OrderError, OrderService

LOC = get_location("loc_demo")
NOW = lambda: datetime(2026, 12, 19, 12, 10)  # noqa: E731


@pytest.fixture
def svc(tmp_path):
    m = MerchantService(tmp_path / "m.db", now=NOW)
    cat.set_overlay(m)
    yield m
    cat.set_overlay(None)


def ids(r):
    return [d["dish_id"] for d in r.items]


def fields_of(dish_id):
    return MerchantService.dish_fields(cat.get_dish(dish_id))


def test_store_confirmation_makes_dish_visible_in_strict_mode(svc):
    strict = Prefs(allergens=("crustacean",), strict=True, goal="不限", budget=300)
    assert "MD16" not in ids(list_dishes(strict, LOC))
    f = fields_of("MD16")
    f["allergen_crustacean"] = cat.FREE
    svc.save_dish("M05", "MD16", f, confirmed=True)
    assert "MD16" in ids(list_dishes(strict, LOC))
    d = cat.get_dish("MD16")
    assert d["store_confirmed_on"] == "2026-12-19" and d["allergen_basis"] == "店家確認"


def test_unconfirmed_save_is_team_annotation(svc):
    svc.save_dish("M05", "MD14", fields_of("MD14"), confirmed=False)
    assert cat.get_dish("MD14")["store_confirmed_on"] is None


def test_versions_recorded(svc):
    svc.save_dish("M05", "MD14", fields_of("MD14"))
    svc.save_dish("M05", "MD14", {**fields_of("MD14"), "price_twd": 160}, confirmed=True)
    v = svc.versions("MD14")
    assert [x["version"] for x in v] == [2, 1] and v[0]["confirmed"] == 1
    assert cat.get_dish("MD14")["price_twd"] == 160


def test_cannot_edit_other_store_dish(svc):
    with pytest.raises(OrderError) as e:
        svc.save_dish("M04", "MD14", fields_of("MD14"))
    assert e.value.code == "FORBIDDEN"


@pytest.mark.parametrize("change,msg", [({"name": " "}, "名稱"), ({"price_twd": 0}, "價格"),
                                        ({"kcal": "abc"}, "數字"), ({"allergen_fish": "大概沒有"}, "過敏原")])
def test_validation(svc, change, msg):
    with pytest.raises(OrderError) as e:
        svc.save_dish("M05", "MD14", {**fields_of("MD14"), **change})
    assert msg in e.value.message


def test_new_dish_and_unknown_is_default(svc):
    new = svc.save_dish("M05", None, {"name": "新菜", "price_twd": 120})
    assert new == "MD31"
    d = cat.get_dish(new)
    assert d["store_id"] == "M05" and d["is_demo"] and not d["has_nutrition"]
    assert all(d[f"allergen_{k}"] == cat.UNKNOWN for k in cat.ALLERGEN_KEYS)   # 不替店家猜測


def test_unavailable_and_sold_out_hidden_and_not_orderable(svc, tmp_path):
    p = Prefs(goal="不限", budget=300)
    svc.set_available("M05", "MD14", False)
    assert "MD14" not in ids(list_dishes(p, LOC))
    svc.save_dish("M05", "MD14", {**fields_of("MD14"), "available": True, "sold_out": True})
    assert "MD14" not in ids(list_dishes(p, LOC))
    orders = OrderService(tmp_path / "o.db", now=NOW)
    with pytest.raises(OrderError) as e:
        orders.create("u", "M05", [{"dish_id": "MD14"}], "個人外帶")
    assert e.value.code == "ORDER_ITEM_UNAVAILABLE"


def test_paused_store_hidden_and_rejected(svc, tmp_path):
    svc.set_accepting("M01", False)
    r = list_dishes(Prefs(goal="不限", budget=300), LOC)
    assert not any(d["store_id"] == "M01" for d in r.items)
    orders = OrderService(tmp_path / "o.db", now=NOW)
    with pytest.raises(OrderError) as e:
        orders.create("u", "M01", [{"dish_id": "MD01"}], "個人外帶")
    assert e.value.code == "ORDER_BRANCH_CLOSED"
    for s in ("M02", "M04", "M05", "M06", "M07"):
        svc.set_accepting(s, False)
    df = cat.dishes_with_store()
    partner_only = df[df.is_partner]
    assert list_dishes(Prefs(goal="不限", budget=300), LOC, df=partner_only).reason == ALL_CLOSED


def test_settings_validation(svc):
    assert svc.get_settings("M01")["seat_hold_min"] == 15
    with pytest.raises(OrderError):
        svc.save_settings("M01", {"max_per_slot": 0})


GOOD_APP = {"name": "測試店", "tax_id": "12345678", "owner": "王小明", "phone": "07-1234567",
            "email": "Shop@Example.com", "address": "高雄市", "kind": "便當", "license_file": "a.pdf",
            "agree_data": True, "agree_allergen": True, "agree_terms": True}


def test_application_submit_and_lookup(svc):
    app_id = svc.submit_application(GOOD_APP)
    assert app_id == "AP-0001"
    assert svc.get_application("ap-0001", "shop@example.com")["status"] == "reviewing"
    assert svc.get_application("AP-0001", "other@example.com") is None


@pytest.mark.parametrize("change", [{"tax_id": "1234"}, {"email": "bad"}, {"agree_terms": False},
                                    {"license_file": None}, {"name": ""}])
def test_application_validation(svc, change):
    with pytest.raises(OrderError):
        svc.submit_application({**GOOD_APP, **change})


def test_stats_hide_details_for_small_samples(svc, tmp_path):
    orders = OrderService(tmp_path / "o.db", now=NOW)
    for _ in range(2):
        o = orders.create("u1", "M01", [{"dish_id": "MD01", "qty": 2}], "個人外帶")
        orders.pay(o["order_id"])
    s = svc.stats(orders.list_for_store("M01"), days=7)
    assert s["orders"] == 2 and s["revenue"] == 168 * 4 and s["avg"] == 336
    assert s["top_dishes"] == [("蒜香舒肥雞胸藜麥碗", 4)]
    assert s["scenarios"] is None and s["repeat_rate"] is None    # 樣本少於 5 筆不顯示細項
    assert len(s["daily"]) == 7 and s["daily"][-1] == ("2026-12-19", 2)


def test_auth_login_and_lockout(tmp_path):
    f = tmp_path / "acc.csv"
    f.write_text("email,store_id,manager_name,password,note\na@x.test,M01,王店長,pw-123,示範\n", encoding="utf-8")
    t = [0.0]
    auth = AuthService(f, clock=lambda: t[0])
    assert auth.login("A@x.test", "pw-123")["store_id"] == "M01"
    for _ in range(5):
        with pytest.raises(OrderError) as e:
            auth.login("a@x.test", "wrong")
        assert e.value.code == "AUTH_INVALID_CREDENTIALS"
    with pytest.raises(OrderError) as e:
        auth.login("a@x.test", "pw-123")
    assert e.value.code == "AUTH_ACCOUNT_LOCKED"
    t[0] = 301
    assert auth.login("a@x.test", "pw-123")["manager_name"] == "王店長"
    assert "hash" not in auth.account("a@x.test")


def test_demo_accounts_only_for_partner_stores():
    auth = AuthService()
    stores, _ = cat.catalog()
    for acc in auth._accounts.values():
        assert stores.loc[acc["store_id"], "is_partner"]
