"""訂單、狀態機、取餐碼與核銷（system-design 4-5 至 4-8、6-4）。

資料存在 SQLite。金額一律由伺服器依目錄價格重算。
畫面與資料都不記錄、不顯示任何備餐或等待時間。
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from . import catalog as cat

DEFAULT_DB = Path(__file__).resolve().parent.parent / "instance" / "quickbite.db"

SCENARIOS = ("個人外帶", "商務內用", "送至客戶處")
DELIVERY_FEE = 50  # 送至客戶處的外送費【假設】

STATUS_LABEL = {
    "pending_payment": "待付款",
    "placed": "已送出",
    "accepted": "已接單",
    "preparing": "製作中",
    "ready": "可取餐",
    "delivering": "外送中",
    "completed": "已完成",
    "cancelled": "已取消",
    "rejected": "店家拒單",
    "expired": "逾時",
    "no_show": "未取餐",
    "refunded": "已退款",
}

TRANSITIONS = {
    "pending_payment": {"placed", "expired", "cancelled"},
    "placed": {"accepted", "rejected", "cancelled", "expired"},
    "accepted": {"preparing", "cancelled"},
    "preparing": {"ready"},
    "ready": {"completed", "delivering", "no_show"},
    "delivering": {"completed"},
    "cancelled": {"refunded"},
    "rejected": {"refunded"},
    "expired": {"refunded"},
    "no_show": {"refunded"},
    "completed": set(),
    "refunded": set(),
}
REJECT_REASONS = ("餐點售完", "店家忙碌", "已打烊")
PAY_FAIL_REASONS = ("餘額不足", "連線逾時", "銀行拒絕")
PAYMENT_HOLD_MIN = 15          # 待付款保留分鐘數【假設】
ACCEPT_TIMEOUT_MIN = 5         # 店家未接單自動拒單退款【假設】
PICKUP_TIMEOUT_MIN = 30        # 可取餐後未取餐 → 未取餐（不退款）【假設】
TIMEOUT_REASON = f"店家未在 {ACCEPT_TIMEOUT_MIN} 分鐘內接單"
ACTIVE = ("pending_payment", "placed", "accepted", "preparing", "ready", "delivering")
CANCELLABLE = ("placed", "accepted")


class OrderError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message or code


def compute_amount(lines: list[tuple[int, int]], scenario: str) -> tuple[int, int, int]:
    """(單價, 份數) 列表 → (小計, 外送費, 應付)。新台幣整數元，含稅。"""
    subtotal = sum(int(p) * int(q) for p, q in lines)
    fee = DELIVERY_FEE if scenario == "送至客戶處" else 0
    return subtotal, fee, subtotal + fee


def pickup_code_for(n: int) -> str:
    """當日第 n 張（從 0 起）取餐碼：A01…A99、B01…，Z99 之後循環。"""
    letter = chr(ord("A") + (n // 99) % 26)
    return f"{letter}{n % 99 + 1:02d}"


def allergy_note_for(allergen_keys) -> str:
    labels = [cat.ALLERGEN_LABEL[k] for k in allergen_keys if k in cat.ALLERGEN_LABEL]
    return f"{'、'.join(labels)}過敏" if labels else ""


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    store_id TEXT NOT NULL,
    scenario TEXT NOT NULL,
    arrival_time TEXT,
    party_size INTEGER,
    address TEXT,
    subtotal INTEGER NOT NULL,
    delivery_fee INTEGER NOT NULL,
    total INTEGER NOT NULL,
    status TEXT NOT NULL,
    pickup_code TEXT,
    pickup_date TEXT,
    allergy_note TEXT NOT NULL DEFAULT '',
    payment_method TEXT,
    invoice_type TEXT,
    invoice_value TEXT,
    idempotency_key TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    dish_id TEXT NOT NULL,
    name TEXT NOT NULL,
    unit_price INTEGER NOT NULL,
    qty INTEGER NOT NULL CHECK (qty > 0)
);
CREATE TABLE IF NOT EXISTS order_status_history (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    from_status TEXT,
    to_status TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_orders_store ON orders(store_id, status);
CREATE INDEX IF NOT EXISTS ix_orders_user ON orders(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_pickup ON orders(store_id, pickup_date, pickup_code);
CREATE TABLE IF NOT EXISTS reviews (
    order_id TEXT PRIMARY KEY REFERENCES orders(order_id),
    store_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    allergen_ok INTEGER,
    created_at TEXT NOT NULL
);
"""
MIGRATIONS = {"reject_reason": "TEXT", "pay_fail_reason": "TEXT"}


class OrderService:
    def __init__(self, db_path: str | Path = DEFAULT_DB, now=datetime.now):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._now = now
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if self.db_path == ":memory:" else None
        with self._conn() as c:
            c.executescript(SCHEMA)
            cols = {r[1] for r in c.execute("PRAGMA table_info(orders)")}
            for col, typ in MIGRATIONS.items():   # 舊資料庫補欄位
                if col not in cols:
                    c.execute(f"ALTER TABLE orders ADD COLUMN {col} {typ}")

    # ---------- 內部 ----------
    def _conn(self) -> sqlite3.Connection:
        conn = self._mem or sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ts(self) -> str:
        return self._now().isoformat(timespec="seconds")

    def _row(self, c, order_id) -> dict:
        r = c.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
        if r is None:
            raise OrderError("VALIDATION_FAILED", "訂單不存在")
        d = dict(r)
        d["items"] = [dict(i) for i in c.execute(
            "SELECT dish_id, name, unit_price, qty FROM order_items WHERE order_id=?", (order_id,))]
        d["status_label"] = STATUS_LABEL[d["status"]]
        return d

    def _move(self, c, order: dict, to: str) -> None:
        frm = order["status"]
        if to not in TRANSITIONS[frm]:
            raise OrderError("VALIDATION_FAILED", f"不可從「{STATUS_LABEL[frm]}」改為「{STATUS_LABEL[to]}」")
        ts = self._ts()
        c.execute("UPDATE orders SET status=?, updated_at=? WHERE order_id=?", (to, ts, order["order_id"]))
        c.execute("INSERT INTO order_status_history VALUES (?,?,?,?)", (order["order_id"], frm, to, ts))
        order["status"] = to

    def _transition(self, order_id: str, *steps: str, store_id: str | None = None) -> dict:
        with self._conn() as c:
            order = self._row(c, order_id)
            if store_id is not None and order["store_id"] != store_id:
                raise OrderError("FORBIDDEN", "此訂單不屬於你的店家")
            for to in steps:
                self._move(c, order, to)
            return self._row(c, order_id)

    # ---------- 顧客端 ----------
    def create(self, user_id: str, store_id: str, items: list[dict], scenario: str,
               user_allergens=(), allergen_ack: bool = False, idempotency_key: str | None = None,
               arrival_time: str | None = None, party_size: int | None = None,
               address: str | None = None, payment_method: str | None = None,
               invoice_type: str | None = None, invoice_value: str | None = None) -> dict:
        """建立 pending_payment 訂單。items：[{dish_id, qty}]。"""
        if idempotency_key:
            with self._conn() as c:
                r = c.execute("SELECT order_id FROM orders WHERE idempotency_key=?", (idempotency_key,)).fetchone()
                if r:
                    return self._row(c, r["order_id"])  # 重複送單：回傳同一筆

        store = cat.get_store(store_id)
        if store is None:
            raise OrderError("VALIDATION_FAILED", "店家不存在")
        if not store["is_partner"]:
            raise OrderError("ORDER_STORE_NOT_PARTNER", "這家店尚未開放線上預訂")
        if store.get("suspended", False):
            raise OrderError("ORDER_BRANCH_CLOSED", "這家店目前暫停合作")
        if not store.get("accepting", True):
            raise OrderError("ORDER_BRANCH_CLOSED", "店家今日暫停接單")
        if scenario not in SCENARIOS:
            raise OrderError("VALIDATION_FAILED", "用餐情境不正確")
        if scenario == "商務內用" and (not arrival_time or not party_size or int(party_size) < 1):
            raise OrderError("VALIDATION_FAILED", "商務內用需填到店時間與人數")
        if scenario == "送至客戶處" and not (address or "").strip():
            raise OrderError("VALIDATION_FAILED", "送至客戶處需填送餐地址")
        if invoice_type == "統編" and not ((invoice_value or "").isdigit() and len(invoice_value) == 8):
            raise OrderError("VALIDATION_FAILED", "統一編號需為 8 碼數字")
        if not items:
            raise OrderError("VALIDATION_FAILED", "沒有選擇餐點")

        lines, conflicts = [], []
        for it in items:
            dish = cat.get_dish(it["dish_id"])
            qty = int(it.get("qty", 1))
            if dish is None or dish["store_id"] != store_id or not dish.get("available", True)                     or dish.get("sold_out", False):
                raise OrderError("ORDER_ITEM_UNAVAILABLE", "餐點已售完或下架")
            if qty < 1:
                raise OrderError("VALIDATION_FAILED", "份數至少 1 份")
            for a in user_allergens:
                if dish.get(f"allergen_{a}") == cat.CONTAINS:
                    conflicts.append(f"{dish['name']}含有{cat.ALLERGEN_LABEL[a]}")
            lines.append((dish, qty))
        if conflicts and not allergen_ack:
            raise OrderError("ORDER_ALLERGEN_CONFLICT", "；".join(conflicts))

        subtotal, fee, total = compute_amount([(int(d["price_twd"]), q) for d, q in lines], scenario)
        ts = self._ts()
        with self._conn() as c:
            n = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            order_id = f"QB{n + 1:04d}"
            while c.execute("SELECT 1 FROM orders WHERE order_id=?", (order_id,)).fetchone():
                order_id = f"QB{uuid.uuid4().hex[:6].upper()}"
            c.execute(
                "INSERT INTO orders (order_id, user_id, store_id, scenario, arrival_time, party_size, address,"
                " subtotal, delivery_fee, total, status, allergy_note, payment_method, invoice_type,"
                " invoice_value, idempotency_key, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (order_id, user_id, store_id, scenario, arrival_time,
                 int(party_size) if party_size else None, address, subtotal, fee, total,
                 "pending_payment", allergy_note_for(user_allergens), payment_method,
                 invoice_type, invoice_value, idempotency_key, ts, ts))
            c.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)",
                          [(order_id, d["dish_id"], d["name"], int(d["price_twd"]), q) for d, q in lines])
            c.execute("INSERT INTO order_status_history VALUES (?,?,?,?)",
                      (order_id, None, "pending_payment", ts))
            return self._row(c, order_id)

    def pay(self, order_id: str, success: bool = True, fail_reason: str | None = None,
            payment_method: str | None = None) -> dict:
        """模擬付款。成功轉 placed 並配發當日取餐碼；失敗維持待付款（保留 15 分鐘），沒有扣款。"""
        with self._conn() as c:
            order = self._row(c, order_id)
            if order["status"] == "pending_payment":
                created = datetime.fromisoformat(order["created_at"])
                if (self._now() - created).total_seconds() > PAYMENT_HOLD_MIN * 60:
                    self._move(c, order, "expired")
                    c.commit()
                    raise OrderError("VALIDATION_FAILED", f"超過 {PAYMENT_HOLD_MIN} 分鐘未完成付款，訂單已逾時，請重新下單")
            if payment_method:
                c.execute("UPDATE orders SET payment_method=? WHERE order_id=?", (payment_method, order_id))
            if not success:
                reason = fail_reason if fail_reason in PAY_FAIL_REASONS else "銀行拒絕"
                c.execute("UPDATE orders SET pay_fail_reason=? WHERE order_id=?", (reason, order_id))
                c.commit()
                raise OrderError("PAYMENT_FAILED", reason)
            self._move(c, order, "placed")
            today = self._now().date().isoformat()
            n = c.execute("SELECT COUNT(*) FROM orders WHERE store_id=? AND pickup_date=?",
                          (order["store_id"], today)).fetchone()[0]
            c.execute("UPDATE orders SET pickup_code=?, pickup_date=? WHERE order_id=?",
                      (pickup_code_for(n), today, order_id))
            return self._row(c, order_id)

    def cancel(self, order_id: str, user_id: str | None = None) -> dict:
        """顧客取消：已送出、已接單可免費取消並全額退款；之後不可取消。"""
        order = self.get(order_id)
        if user_id is not None and order["user_id"] != user_id:
            raise OrderError("FORBIDDEN")
        if order["status"] not in CANCELLABLE:
            raise OrderError("ORDER_CANNOT_CANCEL", "店家已開始製作，無法取消，請聯絡客服")
        return self._transition(order_id, "cancelled", "refunded")

    def abandon(self, order_id: str, user_id: str | None = None) -> dict:
        """付款失敗後「返回修改訂單」：放棄這筆未付款的訂單（沒有扣款，不需退款）。"""
        order = self.get(order_id)
        if user_id is not None and order["user_id"] != user_id:
            raise OrderError("FORBIDDEN")
        if order["status"] != "pending_payment":
            raise OrderError("VALIDATION_FAILED", "只有待付款的訂單可以放棄")
        return self._transition(order_id, "cancelled")

    # ---------- 評價（F06） ----------
    def submit_review(self, order_id: str, user_id: str, rating: int, comment: str = "",
                      allergen_ok: bool | None = None) -> None:
        order = self.get(order_id)
        if order["user_id"] != user_id:
            raise OrderError("FORBIDDEN")
        if order["status"] != "completed":
            raise OrderError("VALIDATION_FAILED", "取餐完成後才能評價")
        if not (isinstance(rating, int) and 1 <= rating <= 5):
            raise OrderError("VALIDATION_FAILED", "請選擇 1 到 5 顆星")
        with self._conn() as c:
            if c.execute("SELECT 1 FROM reviews WHERE order_id=?", (order_id,)).fetchone():
                raise OrderError("VALIDATION_FAILED", "這筆訂單已經評價過了")
            c.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)",
                      (order_id, order["store_id"], user_id, rating, (comment or "").strip()[:300],
                       None if allergen_ok is None else int(allergen_ok), self._ts()))

    def get_review(self, order_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM reviews WHERE order_id=?", (order_id,)).fetchone()
        return dict(r) if r else None

    def store_rating(self, store_id: str) -> tuple[float | None, int]:
        with self._conn() as c:
            avg, n = c.execute("SELECT AVG(rating), COUNT(*) FROM reviews WHERE store_id=?", (store_id,)).fetchone()
        return (round(avg, 1) if avg is not None else None, n)

    def sweep(self) -> int:
        """套用逾時規則（system-design 4-7），回傳處理筆數。讀取訂單前呼叫，不需要背景排程。"""
        now = self._now()
        rules = (("pending_payment", PAYMENT_HOLD_MIN, ("expired",), None),
                 ("placed", ACCEPT_TIMEOUT_MIN, ("rejected", "refunded"), TIMEOUT_REASON),
                 ("ready", PICKUP_TIMEOUT_MIN, ("no_show",), None))
        n = 0
        with self._conn() as c:
            for status, minutes, steps, reason in rules:
                rows = c.execute(
                    "SELECT o.order_id, MAX(h.at) AS since FROM orders o JOIN order_status_history h"
                    " ON h.order_id = o.order_id AND h.to_status = o.status WHERE o.status=? GROUP BY o.order_id",
                    (status,)).fetchall()
                for r in rows:
                    if (now - datetime.fromisoformat(r["since"])).total_seconds() <= minutes * 60:
                        continue
                    order = self._row(c, r["order_id"])
                    for to in steps:
                        self._move(c, order, to)
                    if reason:
                        c.execute("UPDATE orders SET reject_reason=? WHERE order_id=?", (reason, r["order_id"]))
                    n += 1
        return n

    def get(self, order_id: str) -> dict:
        self.sweep()
        with self._conn() as c:
            return self._row(c, order_id)

    def history(self, order_id: str) -> list[str]:
        """訂單經過的狀態，依時間先後。"""
        with self._conn() as c:
            return [r[0] for r in c.execute(
                "SELECT to_status FROM order_status_history WHERE order_id=? ORDER BY rowid", (order_id,))]

    def list_for_user(self, user_id: str) -> list[dict]:
        self.sweep()
        with self._conn() as c:
            ids = [r[0] for r in c.execute(
                "SELECT order_id FROM orders WHERE user_id=? ORDER BY created_at DESC, order_id DESC", (user_id,))]
            return [self._row(c, i) for i in ids]

    def list_all(self, since: str | None = None) -> list[dict]:
        """全平台訂單（管理端匯總用）。since：ISO 日期，只取該日之後建立的訂單。"""
        self.sweep()
        with self._conn() as c:
            q, args = "SELECT order_id FROM orders", []
            if since:
                q, args = q + " WHERE created_at >= ?", [since]
            ids = [r[0] for r in c.execute(q + " ORDER BY created_at, order_id", args)]
            return [self._row(c, i) for i in ids]

    def ratings(self) -> dict[str, tuple[float, int]]:
        """各店平均星等與則數。"""
        with self._conn() as c:
            return {r[0]: (round(r[1], 1), r[2]) for r in c.execute(
                "SELECT store_id, AVG(rating), COUNT(*) FROM reviews GROUP BY store_id")}

    # ---------- 店家端 ----------
    def list_for_store(self, store_id: str, statuses=None) -> list[dict]:
        self.sweep()
        with self._conn() as c:
            q = "SELECT order_id FROM orders WHERE store_id=?"
            args = [store_id]
            if statuses:
                q += f" AND status IN ({','.join('?' * len(statuses))})"
                args += list(statuses)
            ids = [r[0] for r in c.execute(q + " ORDER BY created_at, order_id", args)]
            return [self._row(c, i) for i in ids]

    def accept(self, order_id, store_id=None):
        return self._transition(order_id, "accepted", store_id=store_id)

    def reject(self, order_id, store_id=None, reason: str | None = None):
        """店家拒單：記錄原因（顧客端會看到），自動全額退款。"""
        if reason is not None and reason not in REJECT_REASONS:
            raise OrderError("VALIDATION_FAILED", "請選擇拒單原因")
        self._transition(order_id, "rejected", "refunded", store_id=store_id)   # 先檢查歸屬與狀態
        with self._conn() as c:
            c.execute("UPDATE orders SET reject_reason=? WHERE order_id=?", (reason, order_id))
            return self._row(c, order_id)

    def mark_preparing(self, order_id, store_id=None):
        return self._transition(order_id, "preparing", store_id=store_id)

    def mark_ready(self, order_id, store_id=None):
        return self._transition(order_id, "ready", store_id=store_id)

    def redeem_token(self, store_id: str, token: str, key: bytes) -> dict:
        """掃 QR 核銷：驗證簽章與到期時間，且 QR 上的取餐碼要對得上這筆訂單。"""
        from .pickup import parse_token
        info = parse_token(key, token)
        order = self.get(info["order_id"])
        if order["store_id"] != store_id or order["pickup_code"] != info["pickup_code"]:
            raise OrderError("PICKUP_CODE_INVALID", "這個 QR 不是本店的訂單")
        return self.redeem(store_id, info["pickup_code"])

    def redeem(self, store_id: str, code: str) -> dict:
        """核銷取餐碼：驗證屬於該店、當日、狀態為可取餐、未被核銷。"""
        code = (code or "").strip().upper()
        today = self._now().date().isoformat()
        self.sweep()
        with self._conn() as c:
            r = c.execute("SELECT order_id FROM orders WHERE store_id=? AND pickup_date=? AND pickup_code=?",
                          (store_id, today, code)).fetchone()
            if r is None:
                raise OrderError("PICKUP_CODE_INVALID", "取餐碼不存在")
            order = self._row(c, r["order_id"])
            if order["status"] == "completed":
                raise OrderError("PICKUP_CODE_USED", "取餐碼已核銷")
            if order["status"] != "ready":
                raise OrderError("VALIDATION_FAILED", f"訂單目前為「{order['status_label']}」，尚不能核銷")
            self._move(c, order, "completed")
            return self._row(c, order["order_id"])
