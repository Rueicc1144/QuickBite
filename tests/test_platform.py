"""平台總覽：所有店家的匯總指標、需要處理的店家、平台數字、單店詳情。"""
from datetime import datetime, timedelta

import pytest

from services import catalog as cat
from services.admin import AdminService, PlatformStats
from services.merchant import MerchantService
from services.orders import ACCEPT_TIMEOUT_MIN, OrderService

T0 = datetime(2026, 12, 21, 12, 0)


@pytest.fixture
def env(tmp_path):
    clock = {"now": T0}
    now = lambda: clock["now"]  # noqa: E731
    db = tmp_path / "db.sqlite"
    m = MerchantService(db, now=now)
    cat.set_overlay(m)
    a = AdminService(m, now=now)
    o = OrderService(db, now=now)
    yield m, a, o, PlatformStats(a, o, now=now), clock
    cat.set_overlay(None)


def order(o, store="M01", dish="MD01"):
    return o.pay(o.create("u1", store, [{"dish_id": dish}], "個人外帶")["order_id"])


def by_id(rows):
    return {r["store_id"]: r for r in rows}


def test_all_stores_listed_with_types(env):
    *_, p, _ = env
    rows = by_id(p.store_rows())
    assert len(rows) == 19
    assert rows["M01"]["type"] == "合作店家" and rows["M03"]["type"] == "非合作（示範）"
    assert rows["S01"]["type"] == "真實店家（僅供參考）" and rows["S01"]["status"] == "僅供參考"
    assert rows["M01"]["completeness"] == 100
    assert rows["S01"]["nutrition_pct"] == 83                  # Woopen 6 道中 5 道有營養（D06 未標示）
    assert rows["M02"]["completeness"] == 75                   # MD05 的 8 項都未確認
    assert rows["S06"]["coord"] == rows["S07"]["coord"] == "與其他店家重疊"
    assert rows["S01"]["coord"] == "待人工核對" and rows["M01"]["coord"] == "正常"


def test_orders_revenue_and_reject_rate(env):
    m, a, o, p, clock = env
    for _ in range(4):
        x = order(o)
        for step in (o.accept, o.mark_preparing, o.mark_ready):
            step(x["order_id"])
        o.redeem("M01", x["pickup_code"])
    o.reject(order(o)["order_id"], reason="店家忙碌")
    r = by_id(p.store_rows())["M01"]
    assert r["today_orders"] == 5 and r["month_orders"] == 5
    assert r["month_revenue"] == 168 * 4                       # 拒單已退款，不算營業額
    assert r["rejected"] == 1 and r["reject_rate"] == 0.2
    assert any("拒單率 20%" in t for x in p.attention(p.store_rows()) if x["store_id"] == "M01" for t in x["reasons"])


def test_reject_rate_hidden_for_small_samples(env):
    _, _, o, p, _ = env
    o.reject(order(o)["order_id"], reason="店家忙碌")
    assert by_id(p.store_rows())["M01"]["reject_rate"] is None


def test_timeouts_and_waiting(env):
    _, _, o, p, clock = env
    order(o); order(o)
    assert p.summary(p.store_rows())["waiting"] == 2
    clock["now"] = T0 + timedelta(minutes=ACCEPT_TIMEOUT_MIN + 1)
    rows = p.store_rows()
    assert by_id(rows)["M01"]["timeouts_7d"] == 2
    s = p.summary(rows)
    assert s["today_timeouts"] == 2 and s["waiting"] == 0
    assert any("逾時未接單 2 筆" in t for x in p.attention(rows) for t in x["reasons"])


def test_summary_status_counts(env):
    m, a, _, p, _ = env
    m.set_accepting("M02", False)
    a.suspend("M04", "admin", "客訴過多", "", 0)
    s = p.summary(p.store_rows())
    assert (s["partners"], s["active"], s["paused"], s["suspended"]) == (6, 4, 1, 1)
    assert len(s["trend"]) == 7


def test_open_reports_and_detail(env):
    _, a, o, p, _ = env
    a.submit_report("MD14", "crustacean", "x")
    rows = by_id(p.store_rows())
    assert rows["M05"]["open_reports"] == 1
    a.suspend("M05", "admin", "其他", "測試", 0)
    order(o, "M01")
    d = p.store_detail("M05")
    assert d["reports"][0]["dish_id"] == "MD14"
    assert [l["action"] for l in d["logs"]] == ["暫停合作"]
    assert p.store_detail("M01")["status_dist"] == {"已送出": 1}
    assert p.store_detail("XX") is None


def test_attention_puts_food_safety_before_coordinates(env):
    _, a, _, p, _ = env
    a.submit_report("MD14", "crustacean")
    att = p.attention(p.store_rows())
    coord_only = [all(t.startswith("座標") for t in x["reasons"]) for x in att]
    assert coord_only == sorted(coord_only)                    # 只有座標問題的排在最後
    first = [x["store_id"] for x, c in zip(att, coord_only) if not c]
    assert set(first) == {"M02", "M05"}                        # M02 標註完整度 75%、M05 有回報
