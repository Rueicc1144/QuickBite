from datetime import datetime

import pytest

from services.orders import (DELIVERY_FEE, OrderError, OrderService, compute_amount,
                             pickup_code_for)


@pytest.fixture
def svc(tmp_path):
    return OrderService(tmp_path / "t.db", now=lambda: datetime(2026, 12, 19, 12, 0))


def place(svc, dish="MD01", qty=1, **kw):
    o = svc.create("u1", kw.pop("store", "M01"), [{"dish_id": dish, "qty": qty}],
                   kw.pop("scenario", "個人外帶"), **kw)
    return svc.pay(o["order_id"])


def test_amount():
    assert compute_amount([(168, 2), (195, 1)], "個人外帶") == (531, 0, 531)
    assert compute_amount([(168, 1)], "送至客戶處") == (168, DELIVERY_FEE, 168 + DELIVERY_FEE)


def test_pickup_code_sequence():
    assert [pickup_code_for(i) for i in (0, 1, 98, 99, 26 * 99)] == ["A01", "A02", "A99", "B01", "A01"]


def test_server_recomputes_price_and_auto_allergy_note(svc):
    o = svc.create("u1", "M01", [{"dish_id": "MD01", "qty": 2}], "個人外帶",
                   user_allergens=("crustacean",))
    assert o["status"] == "pending_payment"
    assert o["total"] == 168 * 2
    assert o["allergy_note"] == "甲殼類過敏"


def test_non_partner_rejected_server_side(svc):
    # 6. 非合作店家伺服器端拒絕
    with pytest.raises(OrderError) as e:
        svc.create("u1", "M03", [{"dish_id": "MD08", "qty": 1}], "個人外帶")
    assert e.value.code == "ORDER_STORE_NOT_PARTNER"
    with pytest.raises(OrderError) as e:
        svc.create("u1", "S01", [{"dish_id": "D01", "qty": 1}], "個人外帶")
    assert e.value.code == "ORDER_STORE_NOT_PARTNER"


def test_dish_must_belong_to_store(svc):
    with pytest.raises(OrderError) as e:
        svc.create("u1", "M01", [{"dish_id": "MD03", "qty": 1}], "個人外帶")
    assert e.value.code == "ORDER_ITEM_UNAVAILABLE"


def test_allergen_conflict_needs_ack(svc):
    with pytest.raises(OrderError) as e:
        svc.create("u1", "M01", [{"dish_id": "MD04", "qty": 1}], "個人外帶", user_allergens=("crustacean",))
    assert e.value.code == "ORDER_ALLERGEN_CONFLICT"
    o = svc.create("u1", "M01", [{"dish_id": "MD04", "qty": 1}], "個人外帶",
                   user_allergens=("crustacean",), allergen_ack=True)
    assert o["allergy_note"] == "甲殼類過敏"


@pytest.mark.parametrize("scenario,kw", [
    ("商務內用", {}), ("商務內用", {"arrival_time": "12:15"}), ("送至客戶處", {"address": " "}),
    ("個人外帶", {"invoice_type": "統編", "invoice_value": "1234567"}),
    ("不存在", {}),
])
def test_validation(svc, scenario, kw):
    with pytest.raises(OrderError) as e:
        svc.create("u1", "M01", [{"dish_id": "MD01", "qty": 1}], scenario, **kw)
    assert e.value.code == "VALIDATION_FAILED"


def test_idempotency(svc):
    a = svc.create("u1", "M01", [{"dish_id": "MD01"}], "個人外帶", idempotency_key="k1")
    b = svc.create("u1", "M01", [{"dish_id": "MD01"}], "個人外帶", idempotency_key="k1")
    assert a["order_id"] == b["order_id"]


def test_full_flow_and_redeem(svc):
    o = place(svc, user_allergens=("crustacean",))
    assert o["status"] == "placed" and o["pickup_code"] == "A01"
    # 5. 過敏提醒完整出現在店家端訂單上
    board = svc.list_for_store("M01", ["placed"])
    assert board[0]["allergy_note"] == "甲殼類過敏"
    with pytest.raises(OrderError):
        svc.redeem("M01", "A01")                    # 尚未可取餐
    svc.accept(o["order_id"], store_id="M01")
    svc.mark_preparing(o["order_id"], store_id="M01")
    svc.mark_ready(o["order_id"], store_id="M01")
    with pytest.raises(OrderError) as e:
        svc.redeem("M02", "A01")                    # 別家店不能核銷
    assert e.value.code == "PICKUP_CODE_INVALID"
    done = svc.redeem("M01", "a01")
    assert done["status"] == "completed"
    with pytest.raises(OrderError) as e:
        svc.redeem("M01", "A01")
    assert e.value.code == "PICKUP_CODE_USED"


def test_pickup_codes_per_store(svc):
    assert place(svc)["pickup_code"] == "A01"
    assert place(svc)["pickup_code"] == "A02"
    assert place(svc, dish="MD03", store="M02")["pickup_code"] == "A01"


def test_store_cannot_touch_other_store_order(svc):
    o = place(svc)
    with pytest.raises(OrderError) as e:
        svc.accept(o["order_id"], store_id="M02")
    assert e.value.code == "FORBIDDEN"


def test_invalid_transition(svc):
    o = place(svc)
    with pytest.raises(OrderError):
        svc.mark_ready(o["order_id"])               # 不能跳過接單與製作


def test_cancel_rules(svc):
    o = place(svc)
    c = svc.cancel(o["order_id"], user_id="u1")
    assert c["status"] == "refunded"
    o2 = place(svc)
    svc.accept(o2["order_id"])
    svc.mark_preparing(o2["order_id"])
    with pytest.raises(OrderError) as e:
        svc.cancel(o2["order_id"])
    assert e.value.code == "ORDER_CANNOT_CANCEL"


def test_reject_refunds(svc):
    o = place(svc)
    assert svc.reject(o["order_id"])["status"] == "refunded"


def test_payment_failure_keeps_pending(svc):
    o = svc.create("u1", "M01", [{"dish_id": "MD01"}], "個人外帶")
    with pytest.raises(OrderError) as e:
        svc.pay(o["order_id"], success=False)
    assert e.value.code == "PAYMENT_FAILED"
    assert svc.get(o["order_id"])["status"] == "pending_payment"
