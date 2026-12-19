"""店家後台：餐點與過敏原標註、版本紀錄、接單設定、入駐申請、統計（system-design 6-3 merchant）。

店家的修改存在 SQLite，透過 catalog.set_overlay 套用到顧客端看到的資料。
統計只提供匯總數字，不顯示個別顧客；樣本太少時不顯示細項。
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from . import catalog as cat
from .orders import DEFAULT_DB, OrderError

MIN_SAMPLE = 5  # 少於此筆數時不顯示細項，避免辨識個人
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DISH_FIELDS = ["name", "price_twd", "description", "available", "sold_out_date", "kcal", "protein_g",
               "fat_g", "carb_g", "cross_contact", *[f"allergen_{k}" for k in cat.ALLERGEN_KEYS]]

DEFAULT_SETTINGS = {
    "accepting": True,
    "phone": "",
    "hours_weekday": ["11:00", "14:00"],
    "hours_sat": ["11:00", "14:00"],
    "sunday_closed": True,
    "seat_hold_min": 15,
    "max_per_slot": 20,
    "notify_sound": True,
    "weekly_report": False,
}

APP_STEPS = ["資料已收到", "文件檢查", "定位與菜單核對", "開通後台帳號"]
STORE_KINDS = ["健康餐／輕食", "便當", "其他"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS dish_overrides (
    dish_id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    data TEXT NOT NULL,
    store_confirmed_on TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dish_versions (
    dish_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    data TEXT NOT NULL,
    confirmed INTEGER NOT NULL,
    saved_at TEXT NOT NULL,
    PRIMARY KEY (dish_id, version)
);
CREATE TABLE IF NOT EXISTS store_settings (
    store_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS merchant_applications (
    app_id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    data TEXT NOT NULL,
    status TEXT NOT NULL,
    step INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
-- 以下由平台管理端寫入（services/admin.py），在 apply() 中一併套用到目錄
CREATE TABLE IF NOT EXISTS extra_stores (
    store_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS store_status (
    store_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS merchant_accounts (
    email TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    manager_name TEXT NOT NULL,
    hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activation_tokens (
    token TEXT PRIMARY KEY,
    app_id TEXT NOT NULL,
    email TEXT NOT NULL,
    store_id TEXT NOT NULL,
    manager_name TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS allergen_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dish_id TEXT NOT NULL,
    store_id TEXT NOT NULL,
    allergen TEXT NOT NULL,
    labeled_state TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    resolution TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);
"""


def _clean_num(v):
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise OrderError("VALIDATION_FAILED", f"「{v}」不是數字")
    if f < 0:
        raise OrderError("VALIDATION_FAILED", "數字不能小於 0")
    return f


class MerchantService:
    def __init__(self, db_path: str | Path = DEFAULT_DB, now=datetime.now):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if self.db_path == ":memory:" else None
        self._now = now
        with self._conn() as c:
            c.executescript(SCHEMA)
            cols = {r[1] for r in c.execute("PRAGMA table_info(merchant_applications)")}
            if "decided_at" not in cols:  # 舊資料庫補欄位
                c.execute("ALTER TABLE merchant_applications ADD COLUMN decided_at TEXT")

    def _conn(self):
        conn = self._mem or sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ts(self):
        return self._now().isoformat(timespec="seconds")

    def _today(self) -> str:
        return self._now().date().isoformat()

    # ---------- 套用到目錄 ----------
    def apply(self, stores: pd.DataFrame, dishes: pd.DataFrame):
        today = self._today()
        with self._conn() as c:
            overrides = [dict(r) for r in c.execute("SELECT * FROM dish_overrides")]
            settings = {r["store_id"]: json.loads(r["data"]) for r in c.execute("SELECT * FROM store_settings")}
            extra_stores = [json.loads(r["data"]) for r in c.execute("SELECT data FROM extra_stores")]
            status = {r["store_id"]: dict(r) for r in c.execute("SELECT * FROM store_status")}
        if extra_stores:  # 入駐審核通過後新增的店家
            rows = []
            for s in extra_stores:
                row = {col: None for col in stores.columns}
                row.update(s)
                rows.append(row)
            stores = pd.concat([stores, pd.DataFrame(rows).set_index("store_id", drop=False)])
            for col in ("lat", "lng", "rating"):
                stores[col] = pd.to_numeric(stores[col], errors="coerce")
            stores["is_partner"] = stores["store_type"].str.strip() == cat.PARTNER
            stores["is_demo"] = stores["is_demo"].astype(bool)
            stores["accepting"] = stores["accepting"].fillna(True).astype(bool)
            stores["suspended"] = stores["suspended"].fillna(False).astype(bool)
            stores["phone"] = stores["phone"].fillna("")
        for sid, st in status.items():  # 平台暫停合作
            if sid in stores.index:
                stores.loc[sid, "suspended"] = st["status"] == "suspended"
        for sid, s in settings.items():
            if sid in stores.index:
                stores.loc[sid, "accepting"] = bool(s.get("accepting", True))
                stores.loc[sid, "phone"] = s.get("phone", "")
        new_rows = []
        for o in overrides:
            data = json.loads(o["data"])
            sold_out = data.pop("sold_out_date", None) == today
            data["sold_out"] = sold_out
            data["store_confirmed_on"] = o["store_confirmed_on"]
            if o["dish_id"] in dishes.index:
                for k, v in data.items():
                    if k in dishes.columns:
                        dishes.at[o["dish_id"], k] = v
            else:
                base = {col: None for col in dishes.columns}
                store = stores.loc[o["store_id"]] if o["store_id"] in stores.index else None
                base.update(dish_id=o["dish_id"], store_id=o["store_id"],
                            is_demo=bool(store["is_demo"]) if store is not None else True,
                            allergen_basis="店家自行標註", nutrition_source="店家提供",
                            price_source_url="", price_note="店家後台新增", captured_on=o["updated_at"][:10])
                base.update(data)
                new_rows.append(base)
        if new_rows:
            extra = pd.DataFrame(new_rows).set_index("dish_id", drop=False)
            dishes = pd.concat([dishes, extra])
        for o in overrides:  # 店家確認後，依據改為店家確認
            if o["store_confirmed_on"] and o["dish_id"] in dishes.index:
                dishes.at[o["dish_id"], "allergen_basis"] = "店家確認"
        return stores, dishes

    # ---------- 餐點（M4、M5） ----------
    def _check_owner(self, store_id, dish_id):
        if dish_id is None:
            return None
        d = cat.get_dish(dish_id)
        if d is None:
            raise OrderError("VALIDATION_FAILED", "餐點不存在")
        if d["store_id"] != store_id:
            raise OrderError("FORBIDDEN", "這道餐點不屬於你的店家")
        return d

    def next_dish_id(self) -> str:
        _, dishes = cat.current()
        nums = [int(m.group(1)) for i in dishes.index if (m := re.fullmatch(r"MD(\d+)", str(i)))]
        return f"MD{max(nums, default=0) + 1:02d}"

    def save_dish(self, store_id: str, dish_id: str | None, fields: dict, confirmed: bool = False) -> str:
        """新增或儲存餐點與過敏原標註，並寫入版本紀錄。回傳 dish_id。"""
        self._check_owner(store_id, dish_id)
        name = (fields.get("name") or "").strip()
        if not name:
            raise OrderError("VALIDATION_FAILED", "請填寫餐點名稱")
        price = _clean_num(fields.get("price_twd"))
        if not price or price <= 0:
            raise OrderError("VALIDATION_FAILED", "價格需大於 0")
        data = {"name": name, "price_twd": int(price), "description": (fields.get("description") or "").strip(),
                "available": bool(fields.get("available", True)),
                "sold_out_date": self._today() if fields.get("sold_out") else None,
                "cross_contact": (fields.get("cross_contact") or "").strip() or cat.UNKNOWN}
        for col in ("kcal", "protein_g", "fat_g", "carb_g"):
            data[col] = _clean_num(fields.get(col))
        for key in cat.ALLERGEN_KEYS:
            v = fields.get(f"allergen_{key}", cat.UNKNOWN)
            if v not in cat.TRI_STATE:
                raise OrderError("VALIDATION_FAILED", "過敏原只能選「不含／含有／未確認」")
            data[f"allergen_{key}"] = v
        if dish_id is None:
            dish_id = self.next_dish_id()
        ts = self._ts()
        with self._conn() as c:
            # 勾選確認才記錄日期；沒勾選就回到「團隊標註」
            confirmed_on = self._today() if confirmed else None
            c.execute("INSERT OR REPLACE INTO dish_overrides VALUES (?,?,?,?,?)",
                      (dish_id, store_id, json.dumps(data, ensure_ascii=False), confirmed_on, ts))
            v = c.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM dish_versions WHERE dish_id=?",
                          (dish_id,)).fetchone()[0]
            c.execute("INSERT INTO dish_versions VALUES (?,?,?,?,?)",
                      (dish_id, v, json.dumps(data, ensure_ascii=False), int(confirmed), ts))
        return dish_id

    def set_available(self, store_id: str, dish_id: str, available: bool) -> None:
        d = self._check_owner(store_id, dish_id)
        fields = self.dish_fields(d)
        fields["available"] = available
        self.save_dish(store_id, dish_id, fields, confirmed=bool(d.get("store_confirmed_on")))

    def versions(self, dish_id: str) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute(
                "SELECT version, confirmed, saved_at FROM dish_versions WHERE dish_id=? ORDER BY version DESC",
                (dish_id,))]

    @staticmethod
    def dish_fields(d: dict) -> dict:
        """目錄中的餐點 → 編輯表單欄位。"""
        def n(v):
            return None if v is None or (isinstance(v, float) and v != v) else v
        out = {k: n(d.get(k)) for k in ("name", "price_twd", "description", "kcal", "protein_g", "fat_g", "carb_g")}
        out["available"] = bool(d.get("available", True))
        out["sold_out"] = bool(d.get("sold_out", False))
        out["cross_contact"] = "" if d.get("cross_contact") == cat.UNKNOWN else d.get("cross_contact", "")
        for key in cat.ALLERGEN_KEYS:
            out[f"allergen_{key}"] = d.get(f"allergen_{key}", cat.UNKNOWN)
        return out

    @staticmethod
    def unknown_count(d: dict) -> int:
        return sum(d[f"allergen_{k}"] == cat.UNKNOWN for k in cat.ALLERGEN_KEYS)

    # ---------- 帳號（審核通過後開通） ----------
    def db_account(self, email: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM merchant_accounts WHERE email=?", ((email or "").strip().lower(),)).fetchone()
        return dict(r) if r else None

    def platform_status(self, store_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM store_status WHERE store_id=?", (store_id,)).fetchone()
        return dict(r) if r else None

    def open_reviews(self, store_id: str) -> list[dict]:
        """平台要求店家複核的標註回報。"""
        with self._conn() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM allergen_reports WHERE store_id=? AND status='store_review'", (store_id,))]

    # ---------- 店家設定（M7） ----------
    def get_settings(self, store_id: str) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT data FROM store_settings WHERE store_id=?", (store_id,)).fetchone()
        return {**DEFAULT_SETTINGS, **(json.loads(r["data"]) if r else {})}

    def save_settings(self, store_id: str, changes: dict) -> dict:
        s = {**self.get_settings(store_id), **{k: v for k, v in changes.items() if k in DEFAULT_SETTINGS}}
        if int(s["seat_hold_min"]) < 0 or int(s["max_per_slot"]) < 1:
            raise OrderError("VALIDATION_FAILED", "席位保留分鐘需 ≥ 0，每時段接單數需 ≥ 1")
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO store_settings VALUES (?,?,?)",
                      (store_id, json.dumps(s, ensure_ascii=False), self._ts()))
        return s

    def set_accepting(self, store_id: str, accepting: bool) -> dict:
        return self.save_settings(store_id, {"accepting": bool(accepting)})

    # ---------- 入駐申請（M8、M9） ----------
    def submit_application(self, form: dict) -> str:
        errors = []
        for key, label in (("name", "店名"), ("owner", "負責人姓名"), ("phone", "聯絡電話"),
                           ("email", "聯絡 Email"), ("address", "店家地址")):
            if not (form.get(key) or "").strip():
                errors.append(f"請填寫{label}")
        taxid = (form.get("tax_id") or "").strip()
        if not (taxid.isdigit() and len(taxid) == 8):
            errors.append("統一編號需為 8 碼數字")
        if form.get("email") and not EMAIL_RE.match(form["email"].strip()):
            errors.append("Email 格式不正確")
        if form.get("kind") not in STORE_KINDS:
            errors.append("請選擇店家類型")
        if not form.get("license_file"):
            errors.append("請上傳營業登記證明")
        if not all(form.get(k) for k in ("agree_data", "agree_allergen", "agree_terms")):
            errors.append("請勾選三項同意事項")
        if errors:
            raise OrderError("VALIDATION_FAILED", "；".join(errors))
        with self._conn() as c:
            n = c.execute("SELECT COUNT(*) FROM merchant_applications").fetchone()[0]
            app_id = f"AP-{n + 1:04d}"
            c.execute("INSERT INTO merchant_applications (app_id, email, data, status, step, note, created_at)"
                      " VALUES (?,?,?,?,?,?,?)",
                      (app_id, form["email"].strip().lower(), json.dumps(form, ensure_ascii=False),
                       "reviewing", 1, "", self._ts()))
        return app_id

    def get_application(self, app_id: str, email: str) -> dict | None:
        """以申請編號加 Email 查詢，兩者都要對才回傳（避免他人查到申請資料）。"""
        with self._conn() as c:
            r = c.execute("SELECT * FROM merchant_applications WHERE app_id=? AND email=?",
                          ((app_id or "").strip().upper(), (email or "").strip().lower())).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"])
        return d

    # ---------- 總覽與統計（M2、M6） ----------
    def stats(self, orders: list[dict], days: int = 30) -> dict:
        today = self._now().date()
        start = today - timedelta(days=days - 1)
        valid = [o for o in orders if o["status"] not in ("pending_payment",)]
        in_range = [o for o in valid if start <= date.fromisoformat(o["created_at"][:10]) <= today]
        paid = [o for o in in_range if o["status"] not in ("cancelled", "rejected", "expired", "refunded")]
        revenue = sum(o["total"] for o in paid)
        per_day = Counter(o["created_at"][:10] for o in in_range)
        daily = [((start + timedelta(d)).isoformat(), per_day.get((start + timedelta(d)).isoformat(), 0))
                 for d in range(days)]
        dishes = Counter()
        for o in paid:
            for i in o["items"]:
                dishes[i["name"]] += i["qty"]
        users = Counter(o["user_id"] for o in paid)
        scenarios = Counter(o["scenario"] for o in paid)
        slots = Counter(_slot(o["created_at"]) for o in paid)
        enough = len(paid) >= MIN_SAMPLE
        return {
            "orders": len(in_range),
            "revenue": revenue,
            "avg": round(revenue / len(paid)) if paid else 0,
            "daily": daily,
            "top_dishes": dishes.most_common(5),
            "repeat_rate": round(100 * sum(1 for c in users.values() if c > 1) / len(users)) if enough and users else None,
            "scenarios": {k: round(100 * v / len(paid)) for k, v in scenarios.items()} if enough else None,
            "slots": dict(sorted(slots.items())) if enough else None,
            "sample": len(paid),
        }


def _slot(ts: str) -> str:
    t = datetime.fromisoformat(ts)
    return f"{t.hour:02d}:{'00' if t.minute < 30 else '30'}"
