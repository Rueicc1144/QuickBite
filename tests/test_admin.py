from datetime import date, datetime

import pytest

from services import catalog as cat
from services.admin import CHECKLIST, AdminService, workdays_between
from services.auth import AuthService
from services.filtering import Prefs, list_dishes
from services.locations import get_location
from services.merchant import MerchantService
from services.orders import OrderError, OrderService

LOC = get_location("loc_demo")
NOW = lambda: datetime(2026, 12, 21, 10, 0)  # noqa: E731  週一
APP = {"name": "測試健康餐", "tax_id": "12345678", "owner": "王小明", "phone": "07-1234567",
       "email": "shop@example.test", "address": "高雄市（測試）", "kind": "便當", "license_file": "a.pdf",
       "agree_data": True, "agree_allergen": True, "agree_terms": True}


@pytest.fixture
def env(tmp_path):
    m = MerchantService(tmp_path / "db.sqlite", now=NOW)
    cat.set_overlay(m)
    yield m, AdminService(m, now=NOW), OrderService(tmp_path / "db.sqlite", now=NOW)
    cat.set_overlay(None)


def test_workdays():
    assert workdays_between(date(2026, 12, 18), date(2026, 12, 21)) == 1   # 週五 → 週一
    assert workdays_between(date(2026, 12, 14), date(2026, 12, 21)) == 5


def test_approve_requires_full_checklist_and_creates_store(env):
    m, a, _ = env
    app_id = m.submit_application(APP)
    with pytest.raises(OrderError):
        a.approve(app_id, "admin", CHECKLIST[:3])
    r = a.approve(app_id, "admin", CHECKLIST)
    assert r["store_id"] == "M09"
    s = cat.get_store("M09")
    assert s["is_partner"] and s["is_demo"] and s["name"] == "測試健康餐"
    assert a.get_application(app_id)["status"] == "approved"
    with pytest.raises(OrderError):
        a.reject(app_id, "admin", "太晚了")                       # 已決定的申請不能再改
    assert [l["action"] for l in a.audit()] == ["通過入駐申請"]


def test_activation_creates_login_once(env, tmp_path):
    m, a, _ = env
    app_id = m.submit_application(APP)
    token = a.approve(app_id, "admin", CHECKLIST)["token"]
    with pytest.raises(OrderError):
        a.activate(token, "short")                              # 密碼至少 8 碼
    a.activate(token, "a-long-password")
    with pytest.raises(OrderError):
        a.activate(token, "another-password")                   # 連結只能用一次
    f = tmp_path / "acc.csv"
    f.write_text("email,store_id,manager_name,password,note\n", encoding="utf-8")
    auth = AuthService(f, extra_lookup=m.db_account)
    acc = auth.login("SHOP@example.test", "a-long-password")
    assert acc["store_id"] == "M09" and acc["manager_name"] == "王小明"


def test_request_docs_and_reject_need_reason(env):
    m, a, _ = env
    app_id = m.submit_application(APP)
    with pytest.raises(OrderError):
        a.request_docs(app_id, "admin", " ")
    a.request_docs(app_id, "admin", "營業登記證明不清楚")
    got = m.get_application(app_id, APP["email"])
    assert got["status"] == "need_docs" and got["note"] == "營業登記證明不清楚"
    with pytest.raises(OrderError):
        a.reject(app_id, "admin", "")
    a.reject(app_id, "admin", "資料不符")
    assert a.application_summary()["counts"]["rejected"] == 1


def test_overdue_flag(env):
    m, a, _ = env
    m.submit_application(APP)
    later = AdminService(m, now=lambda: datetime(2026, 12, 28, 10, 0))   # 5 個工作天後
    assert later.list_applications("reviewing")[0]["overdue"]
    assert not a.list_applications("reviewing")[0]["overdue"]


def test_suspend_hides_store_and_blocks_orders(env):
    m, a, orders = env
    o = orders.create("u", "M01", [{"dish_id": "MD01"}], "個人外帶")
    orders.pay(o["order_id"])
    active = sum(x["status"] in ("placed",) for x in orders.list_for_store("M01"))
    with pytest.raises(OrderError):
        a.suspend("M01", "admin", "客訴過多", "", active)         # 有進行中的訂單不能暫停
    orders.reject(o["order_id"])
    a.suspend("M01", "admin", "客訴過多", "多次標註錯誤", 0)
    r = list_dishes(Prefs(goal="不限", budget=999), LOC)
    assert not any(d["store_id"] == "M01" for d in r.items)
    with pytest.raises(OrderError) as e:
        orders.create("u", "M01", [{"dish_id": "MD01"}], "個人外帶")
    assert e.value.code == "ORDER_BRANCH_CLOSED"
    a.resume("M01", "admin")
    assert any(d["store_id"] == "M01" for d in list_dishes(Prefs(goal="不限", budget=999), LOC).items)


def test_partners_completeness(env):
    _, a, orders = env
    rows = {p["store_id"]: p for p in a.partners(orders.list_for_store)}
    assert set(rows) == {"M01", "M02", "M04", "M05", "M06", "M07"}
    assert rows["M01"]["completeness"] == 100                    # M01 每道都逐項標示
    assert rows["M05"]["completeness"] < 100                     # MD16 有未確認


def test_report_downgrade_hides_dish_and_asks_store(env):
    m, a, _ = env
    strict = Prefs(allergens=("crustacean",), strict=True, goal="不限", budget=300)
    assert "MD14" in [d["dish_id"] for d in list_dishes(strict, LOC).items]
    a.submit_report("MD14", "crustacean", "吃了有過敏反應")
    a.submit_report("MD14", "crustacean")
    g = a.report_groups("open")[0]
    assert g["count"] == 2 and g["labeled_state"] == cat.FREE and g["descriptions"] == ["吃了有過敏反應"]
    a.handle_report("MD14", "crustacean", "downgrade", "admin")
    assert cat.get_dish("MD14")["allergen_crustacean"] == cat.UNKNOWN
    assert "MD14" not in [d["dish_id"] for d in list_dishes(strict, LOC).items]   # 寧可少顯示
    assert len(m.open_reviews("M05")) == 2
    a.store_reviewed("M05", "MD14")
    assert m.open_reviews("M05") == [] and a.report_counts()["resolved"] == 1


def test_report_correct_and_dismiss(env):
    _, a, _ = env
    a.submit_report("MD01", "soy")
    a.handle_report("MD01", "soy", "correct", "admin", new_state=cat.UNKNOWN)
    assert cat.get_dish("MD01")["allergen_soy"] == cat.UNKNOWN
    a.submit_report("MD03", "egg")
    a.handle_report("MD03", "egg", "dismiss", "admin")
    assert cat.get_dish("MD03")["allergen_egg"] == cat.CONTAINS
    with pytest.raises(OrderError):
        a.submit_report("MD03", "bogus")


def test_contains_and_free_reports_first(env):
    _, a, _ = env
    a.submit_report("MD16", "crustacean")                        # 未確認
    a.submit_report("MD16", "crustacean")
    a.submit_report("MD01", "fish")                              # 不含
    assert a.report_groups("open")[0]["dish_id"] == "MD01"


def test_demo_admin_account_file():
    from services.auth import ADMINS_CSV
    auth = AuthService(ADMINS_CSV, role="admin")
    acc = next(iter(auth._accounts.values()))
    assert acc["role"] == "admin" and acc["store_id"] is None
