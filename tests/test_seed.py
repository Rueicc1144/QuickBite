"""模擬歷史資料（services/seed.py）：只在空資料庫產生，資料要符合訂單規則，並做出後台要展示的情境。"""
from collections import Counter
from datetime import datetime

import pytest

from services import catalog as cat
from services import seed
from services.admin import AdminService, PlatformStats
from services.merchant import MerchantService
from services.orders import ACTIVE, OrderService

NOW = datetime(2026, 12, 18, 14, 0)   # 週五下午


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    db = str(tmp_path_factory.mktemp("seed") / "qb.db")
    result = seed.seed_if_empty(db, NOW)
    clock = lambda: NOW  # noqa: E731
    orders = OrderService(db, now=clock)
    merchant = MerchantService(db, now=clock)
    admin = AdminService(merchant, now=clock)
    return {"db": db, "result": result, "orders": orders, "merchant": merchant, "admin": admin,
            "platform": PlatformStats(admin, orders, now=clock)}


def test_only_seeds_empty_database(seeded):
    assert seeded["result"]["orders"] > 300
    assert seed.seed_if_empty(seeded["db"], NOW) is None   # 已有資料就不動
    assert len(seeded["orders"].list_all()) == seeded["result"]["orders"]


def test_orders_follow_the_rules(seeded):
    orders = seeded["orders"].list_all()
    assert not [o for o in orders if o["status"] in ACTIVE]       # 不留進行中的訂單到 demo 時
    assert {o["store_id"] for o in orders} <= {"M01", "M02", "M04", "M05", "M06", "M07"}   # 只有合作店家能下單
    for o in orders:
        assert o["created_at"] <= NOW.isoformat()
        for item in o["items"]:
            dish = cat.get_dish(item["dish_id"])
            assert item["unit_price"] == int(dish["price_twd"])
        if o["allergy_note"]:   # 有過敏備註的顧客，不會點到標註「含有」該過敏原的餐點
            for key, label in cat.ALLERGEN_LABEL.items():
                if label in o["allergy_note"]:
                    assert all(cat.get_dish(i["dish_id"])[f"allergen_{key}"] != cat.CONTAINS for i in o["items"])
    today = [o for o in orders if o["pickup_date"] == NOW.date().isoformat() and o["store_id"] == "M01"]
    codes = sorted(o["pickup_code"] for o in today)
    assert codes == [f"A{i:02d}" for i in range(1, len(codes) + 1)]   # 今天的取餐碼從 A01 連續編號


def test_demo_customer_has_history(seeded):
    mine = seeded["orders"].list_for_user("u_demo")
    assert 3 <= len(mine) <= 5
    assert all(o["status"] == "completed" for o in mine)
    assert all(seeded["orders"].get_review(o["order_id"]) for o in mine)
    assert all("甲殼類" in o["allergy_note"] for o in mine)


def test_platform_overview_has_attention_cases(seeded):
    p = seeded["platform"]
    rows = p.store_rows()
    reasons = {r["store_id"]: " ".join(r["reasons"]) for r in p.attention(rows)}
    assert "拒單率" in reasons.get(seed.HIGH_REJECT_STORE, "")
    assert "逾時未接單" in reasons.get(seed.TIMEOUT_STORE, "")
    counts = Counter(o["status"] for o in seeded["orders"].list_all())
    assert counts["no_show"] > 0 and counts["refunded"] > 0
    assert seeded["admin"].report_counts()["open"] == 2
    assert len(seeded["orders"].ratings()) == 6


def test_back_office_records(seeded):
    apps = {a["status"]: a for a in seeded["admin"].list_applications()}
    assert {"reviewing", "need_docs", "rejected"} <= set(apps)
    assert any(a["overdue"] for a in seeded["admin"].list_applications())   # 超過 3 個工作天未處理
    actions = {r["action"] for r in seeded["admin"].audit()}
    assert {"登入管理後台", "要求補件", "退回入駐申請", "處理標註回報"} <= actions
    times = [r["at"] for r in seeded["admin"].audit()]
    assert times == sorted(times, reverse=True)   # 新的在上面，時間順序不會亂
