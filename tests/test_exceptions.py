"""例外情境：付款失敗、逾時、放棄訂單、店家拒單原因、評價、定位。"""
from datetime import datetime, timedelta

import pytest

from services.locations import resolve_location
from services.orders import PAYMENT_HOLD_MIN, OrderError, OrderService

T0 = datetime(2026, 12, 19, 12, 0)


@pytest.fixture
def clock():
    return {"now": T0}


@pytest.fixture
def svc(tmp_path, clock):
    return OrderService(tmp_path / "o.db", now=lambda: clock["now"])


def new_order(svc):
    return svc.create("u1", "M01", [{"dish_id": "MD01"}], "個人外帶", payment_method="Apple Pay")


def test_payment_failure_records_reason_and_retry_with_other_method(svc):
    o = new_order(svc)
    with pytest.raises(OrderError) as e:
        svc.pay(o["order_id"], success=False, fail_reason="餘額不足")
    assert e.value.code == "PAYMENT_FAILED" and e.value.message == "餘額不足"
    got = svc.get(o["order_id"])
    assert got["status"] == "pending_payment" and got["pay_fail_reason"] == "餘額不足"
    assert got["pickup_code"] is None                       # 沒有扣款、沒有取餐碼
    paid = svc.pay(o["order_id"], payment_method="LINE Pay")
    assert paid["status"] == "placed" and paid["payment_method"] == "LINE Pay" and paid["pickup_code"]


def test_payment_after_hold_window_expires(svc, clock):
    o = new_order(svc)
    clock["now"] = T0 + timedelta(minutes=PAYMENT_HOLD_MIN + 1)
    with pytest.raises(OrderError):
        svc.pay(o["order_id"])
    assert svc.get(o["order_id"])["status"] == "expired"


def test_abandon_unpaid_order(svc):
    o = new_order(svc)
    assert svc.abandon(o["order_id"], user_id="u1")["status"] == "cancelled"
    paid = svc.pay(new_order(svc)["order_id"])
    with pytest.raises(OrderError):
        svc.abandon(paid["order_id"])                         # 已付款的不能放棄（要走取消退款）
    with pytest.raises(OrderError) as e:
        svc.abandon(new_order(svc)["order_id"], user_id="someone-else")
    assert e.value.code == "FORBIDDEN"


def test_reject_reason(svc):
    o = svc.pay(new_order(svc)["order_id"])
    with pytest.raises(OrderError):
        svc.reject(o["order_id"], store_id="M01", reason="亂填")
    with pytest.raises(OrderError) as e:
        svc.reject(o["order_id"], store_id="M02", reason="餐點售完")
    assert e.value.code == "FORBIDDEN" and svc.get(o["order_id"])["reject_reason"] is None
    r = svc.reject(o["order_id"], store_id="M01", reason="餐點售完")
    assert r["status"] == "refunded" and r["reject_reason"] == "餐點售完"


def test_review_only_after_completion_and_once(svc):
    o = svc.pay(new_order(svc)["order_id"])
    with pytest.raises(OrderError):
        svc.submit_review(o["order_id"], "u1", 5)
    for step in (svc.accept, svc.mark_preparing, svc.mark_ready):
        step(o["order_id"])
    svc.redeem("M01", o["pickup_code"])
    with pytest.raises(OrderError):
        svc.submit_review(o["order_id"], "u1", 6)
    with pytest.raises(OrderError) as e:
        svc.submit_review(o["order_id"], "u2", 4)
    assert e.value.code == "FORBIDDEN"
    svc.submit_review(o["order_id"], "u1", 4, "好吃", allergen_ok=True)
    assert svc.get_review(o["order_id"])["allergen_ok"] == 1
    assert svc.store_rating("M01") == (4.0, 1)
    with pytest.raises(OrderError):
        svc.submit_review(o["order_id"], "u1", 5)


def test_gps_location():
    assert resolve_location("loc_gps", {"lat": 22.62, "lng": 120.30})["lat"] == 22.62
    no_fix = resolve_location("loc_gps", None)
    assert no_fix["lat"] is None and no_fix["id"] == "loc_gps"
    assert resolve_location("loc_lingya")["id"] == "loc_lingya"


def test_accept_timeout_auto_rejects_and_refunds(svc, clock):
    from services.orders import ACCEPT_TIMEOUT_MIN, TIMEOUT_REASON
    o = svc.pay(new_order(svc)["order_id"])
    clock["now"] = T0 + timedelta(minutes=ACCEPT_TIMEOUT_MIN - 1)
    assert svc.get(o["order_id"])["status"] == "placed"
    clock["now"] = T0 + timedelta(minutes=ACCEPT_TIMEOUT_MIN + 1)
    got = svc.get(o["order_id"])
    assert got["status"] == "refunded" and got["reject_reason"] == TIMEOUT_REASON
    assert "rejected" in svc.history(o["order_id"])


def test_accepted_order_does_not_time_out(svc, clock):
    o = svc.pay(new_order(svc)["order_id"])
    svc.accept(o["order_id"])
    clock["now"] = T0 + timedelta(hours=2)
    assert svc.get(o["order_id"])["status"] == "accepted"


def test_pickup_timeout_no_show_without_refund(svc, clock):
    from services.orders import PICKUP_TIMEOUT_MIN
    o = svc.pay(new_order(svc)["order_id"])
    for step in (svc.accept, svc.mark_preparing, svc.mark_ready):
        step(o["order_id"])
    clock["now"] = T0 + timedelta(minutes=PICKUP_TIMEOUT_MIN + 1)
    assert svc.get(o["order_id"])["status"] == "no_show"
    with pytest.raises(OrderError):
        svc.redeem("M01", o["pickup_code"])


def test_unpaid_order_expires_on_read(svc, clock):
    o = new_order(svc)
    clock["now"] = T0 + timedelta(minutes=PAYMENT_HOLD_MIN + 1)
    assert svc.list_for_user("u1")[0]["status"] == "expired"
