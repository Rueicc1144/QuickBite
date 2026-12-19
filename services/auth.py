"""店家後台登入（system-design 第 9 章，MVP 簡版）。

示範帳號放在 data/demo_accounts.csv（虛構、僅供本機 demo）。載入時把密碼轉成雜湊，
比對時只比雜湊；連續輸錯 5 次鎖定 5 分鐘。
"""
from __future__ import annotations

import csv
import time
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from .orders import OrderError


ACCOUNTS_CSV = Path(__file__).resolve().parent.parent / "data" / "demo_accounts.csv"
MAX_FAILS = 5
LOCK_SECONDS = 300
ADMINS_CSV = ACCOUNTS_CSV.with_name("demo_admins.csv")
MIN_PASSWORD = 8


def hash_password(password: str) -> str:
    if len(password or "") < MIN_PASSWORD:
        raise OrderError("VALIDATION_FAILED", f"密碼至少 {MIN_PASSWORD} 碼")
    return generate_password_hash(password)


class AuthService:
    """role="merchant"：店家帳號（CSV 示範帳號＋審核通過後開通的帳號）；role="admin"：平台管理員。"""

    def __init__(self, path: Path = ACCOUNTS_CSV, clock=time.monotonic, extra_lookup=None, role="merchant"):
        self._accounts = {}
        self.role = role
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                self._accounts[r["email"].strip().lower()] = {
                    "email": r["email"].strip().lower(), "store_id": r.get("store_id") or None,
                    "manager_name": r.get("manager_name") or r.get("name", ""), "role": role,
                    "hash": generate_password_hash(r["password"]),
                }
        self._extra_lookup = extra_lookup   # 例如 MerchantService.db_account
        self._fails: dict[str, list[float]] = {}
        self._clock = clock

    def _find(self, key):
        acc = self._accounts.get(key)
        if acc is None and self._extra_lookup is not None:
            r = self._extra_lookup(key)
            if r:
                acc = {"email": r["email"], "store_id": r["store_id"], "manager_name": r["manager_name"],
                       "role": self.role, "hash": r["hash"]}
        return acc

    def login(self, email: str, password: str) -> dict:
        key = (email or "").strip().lower()
        now = self._clock()
        fails = [t for t in self._fails.get(key, []) if now - t < LOCK_SECONDS]
        if len(fails) >= MAX_FAILS:
            raise OrderError("AUTH_ACCOUNT_LOCKED", "連續登入失敗，請 5 分鐘後再試")
        acc = self._find(key)
        if acc is None or not check_password_hash(acc["hash"], password or ""):
            self._fails[key] = fails + [now]
            raise OrderError("AUTH_INVALID_CREDENTIALS", "帳號或密碼錯誤")
        self._fails.pop(key, None)
        return {k: v for k, v in acc.items() if k != "hash"}

    def account(self, email: str) -> dict | None:
        acc = self._find((email or "").strip().lower())
        return {k: v for k, v in acc.items() if k != "hash"} if acc else None
