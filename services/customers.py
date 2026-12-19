"""顧客帳號（system-design A01、A02、A04、A05）：Email＋密碼註冊與登入、條款同意紀錄、偏好同步。

示範帳號（小葉）放在 data/demo_customers.csv（虛構、僅供本機 demo）。
訪客的偏好暫存在瀏覽器；登入或註冊時合併到帳號，過敏原與收藏取聯集，不會因合併而少掉任何一項過敏原。
"""
from __future__ import annotations

import csv
import json
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from .auth import MIN_PASSWORD, hash_password
from .orders import DEFAULT_DB, OrderError

DEMO_CUSTOMERS_CSV = Path(__file__).resolve().parent.parent / "data" / "demo_customers.csv"
TERMS_VERSION = "2026-12-19"
MAX_FAILS = 5
LOCK_SECONDS = 15 * 60       # 連續失敗 5 次鎖定 15 分鐘【假設，system-design A02】
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UNION_KEYS = ("allergens", "favorites", "notify_stores", "recent_searches")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    hash TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    terms_agreed_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_prefs (
    user_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def merge_prefs(guest: dict | None, saved: dict | None) -> dict:
    """訪客偏好＋帳號偏好。帳號已有的設定優先，但清單類（過敏原、收藏）取聯集。"""
    guest, saved = guest or {}, saved or {}
    if not saved:
        return {**guest, "onboarded": bool(guest.get("onboarded"))}
    out = {**guest, **saved}
    for k in UNION_KEYS:
        merged = list(saved.get(k) or [])
        merged += [x for x in (guest.get(k) or []) if x not in merged]
        out[k] = merged
    out["onboarded"] = bool(saved.get("onboarded") or guest.get("onboarded"))
    return out


class CustomerService:
    def __init__(self, db_path: str | Path = DEFAULT_DB, demo_csv: Path = DEMO_CUSTOMERS_CSV,
                 clock=time.monotonic, now=datetime.now):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if self.db_path == ":memory:" else None
        self._clock, self._now = clock, now
        self._fails: dict[str, list[float]] = {}
        self._demo = {}
        if demo_csv and Path(demo_csv).exists():
            with open(demo_csv, encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    self._demo[r["email"].strip().lower()] = {
                        "user_id": r["user_id"], "email": r["email"].strip().lower(), "name": r["name"],
                        "hash": generate_password_hash(r["password"])}
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        conn = self._mem or sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ts(self):
        return self._now().isoformat(timespec="seconds")

    def _find(self, email: str) -> dict | None:
        key = (email or "").strip().lower()
        if key in self._demo:
            return self._demo[key]
        with self._conn() as c:
            r = c.execute("SELECT * FROM users WHERE email=?", (key,)).fetchone()
        return dict(r) if r else None

    @staticmethod
    def public(u: dict) -> dict:
        return {"user_id": u["user_id"], "email": u["email"], "name": u["name"]}

    def register(self, email: str, name: str, password: str, agree: bool) -> dict:
        email = (email or "").strip().lower()
        errors = []
        if not EMAIL_RE.match(email):
            errors.append("Email 格式不正確")
        if not (name or "").strip():
            errors.append("請填寫暱稱")
        if len(password or "") < MIN_PASSWORD:
            errors.append(f"密碼至少 {MIN_PASSWORD} 碼")
        if not agree:
            errors.append("請先同意服務條款與隱私政策")
        if not errors and self._find(email):
            errors.append("這個 Email 已經註冊，請直接登入")
        if errors:
            raise OrderError("VALIDATION_FAILED", "；".join(errors))
        u = {"user_id": "u_" + secrets.token_hex(4), "email": email, "name": name.strip(),
             "hash": hash_password(password)}
        ts = self._ts()
        with self._conn() as c:
            c.execute("INSERT INTO users VALUES (?,?,?,?,?,?,?)",
                      (u["user_id"], email, u["name"], u["hash"], TERMS_VERSION, ts, ts))
        return self.public(u)

    def login(self, email: str, password: str) -> dict:
        key = (email or "").strip().lower()
        now = self._clock()
        fails = [t for t in self._fails.get(key, []) if now - t < LOCK_SECONDS]
        if len(fails) >= MAX_FAILS:
            raise OrderError("AUTH_ACCOUNT_LOCKED", "連續登入失敗，請 15 分鐘後再試")
        u = self._find(key)
        if u is None or not check_password_hash(u["hash"], password or ""):
            self._fails[key] = fails + [now]
            raise OrderError("AUTH_INVALID_CREDENTIALS", "帳號或密碼錯誤")
        self._fails.pop(key, None)
        return self.public(u)

    def terms_record(self, user_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT terms_version, terms_agreed_at FROM users WHERE user_id=?", (user_id,)).fetchone()
        return dict(r) if r else None

    # ---------- 偏好（B01–B08） ----------
    def get_prefs(self, user_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT data FROM user_prefs WHERE user_id=?", (user_id,)).fetchone()
        return json.loads(r["data"]) if r else None

    def save_prefs(self, user_id: str, prefs: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO user_prefs VALUES (?,?,?)",
                      (user_id, json.dumps(prefs, ensure_ascii=False), self._ts()))
