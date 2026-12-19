"""取餐 QR（system-design 4-6）：短效簽章 token，含訂單編號、取餐碼與到期時間，只能核銷一次。

格式：QB1.<訂單編號>.<取餐碼>.<到期 epoch 秒>.<簽章>
簽章用 HMAC-SHA256；金鑰來自 .env（不寫在程式裡）。只能核銷一次由訂單狀態保證（核銷後轉「已完成」）。
"""
from __future__ import annotations

import hashlib
import hmac
import time

import segno

from .orders import OrderError

PREFIX = "QB1"
TTL_SECONDS = 10 * 60   # QR 有效 10 分鐘【假設】；訂單頁會持續更新成新的 QR


def _sign(key: bytes, payload: str) -> str:
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:20]


def make_token(key: bytes, order_id: str, pickup_code: str, now: float | None = None) -> str:
    exp = int((now if now is not None else time.time()) + TTL_SECONDS)
    payload = f"{PREFIX}.{order_id}.{pickup_code}.{exp}"
    return f"{payload}.{_sign(key, payload)}"


def parse_token(key: bytes, token: str, now: float | None = None) -> dict:
    """驗證簽章與到期時間，回傳 {order_id, pickup_code}。失敗時丟出 PICKUP_CODE_INVALID。"""
    parts = (token or "").strip().split(".")
    if len(parts) != 5 or parts[0] != PREFIX:
        raise OrderError("PICKUP_CODE_INVALID", "QR 內容無法辨識")
    payload, sig = ".".join(parts[:4]), parts[4]
    if not hmac.compare_digest(_sign(key, payload), sig):
        raise OrderError("PICKUP_CODE_INVALID", "QR 簽章不符，可能是偽造或複製的")
    if int(parts[3]) < (now if now is not None else time.time()):
        raise OrderError("PICKUP_CODE_INVALID", "QR 已過期，請顧客重新整理訂單頁")
    return {"order_id": parts[1], "pickup_code": parts[2]}


def is_token(text: str) -> bool:
    return (text or "").strip().startswith(PREFIX + ".")


def qr_data_uri(token: str) -> str:
    """產生 QR 的 SVG（data URI），不需外部服務。"""
    return segno.make(token, error="m").svg_data_uri(scale=4, border=2)
