from datetime import datetime

import pytest

from services.orders import OrderError, OrderService
from services.pickup import TTL_SECONDS, is_token, make_token, parse_token, qr_data_uri

KEY = b"test-key"


def test_roundtrip_and_tamper():
    t = make_token(KEY, "QB0001", "A01", now=1000)
    assert is_token(t) and parse_token(KEY, t, now=1001) == {"order_id": "QB0001", "pickup_code": "A01"}
    with pytest.raises(OrderError):
        parse_token(b"other-key", t, now=1001)                       # 金鑰不同
    forged = t.replace("QB0001", "QB0002")
    with pytest.raises(OrderError):
        parse_token(KEY, forged, now=1001)                          # 改了內容
    with pytest.raises(OrderError):
        parse_token(KEY, t, now=1000 + TTL_SECONDS + 1)              # 過期
    with pytest.raises(OrderError):
        parse_token(KEY, "A01")
    assert qr_data_uri(t).startswith("data:image/svg+xml")


def test_redeem_with_qr_once(tmp_path):
    svc = OrderService(tmp_path / "o.db", now=lambda: datetime(2026, 12, 19, 12, 0))
    o = svc.pay(svc.create("u", "M01", [{"dish_id": "MD01"}], "個人外帶")["order_id"])
    for step in (svc.accept, svc.mark_preparing, svc.mark_ready):
        step(o["order_id"])
    token = make_token(KEY, o["order_id"], o["pickup_code"])
    assert svc.redeem_token("M01", token, KEY)["status"] == "completed"
    with pytest.raises(OrderError) as e:
        svc.redeem_token("M01", token, KEY)                          # 只能核銷一次
    assert e.value.code == "PICKUP_CODE_USED"
    with pytest.raises(OrderError):
        svc.redeem_token("M02", token, KEY)                          # 別家店不能核銷
