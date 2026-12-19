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


class AuthService:
    def __init__(self, path: Path = ACCOUNTS_CSV, clock=time.monotonic):
        self._accounts = {}
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                self._accounts[r["email"].strip().lower()] = {
                    "email": r["email"].strip().lower(), "store_id": r["store_id"],
                    "manager_name": r["manager_name"], "hash": generate_password_hash(r["password"]),
                }
        self._fails: dict[str, list[float]] = {}
        self._clock = clock

    def login(self, email: str, password: str) -> dict:
        key = (email or "").strip().lower()
        now = self._clock()
        fails = [t for t in self._fails.get(key, []) if now - t < LOCK_SECONDS]
        if len(fails) >= MAX_FAILS:
            raise OrderError("AUTH_ACCOUNT_LOCKED", "連續登入失敗，請 5 分鐘後再試")
        acc = self._accounts.get(key)
        if acc is None or not check_password_hash(acc["hash"], password or ""):
            self._fails[key] = fails + [now]
            raise OrderError("AUTH_INVALID_CREDENTIALS", "帳號或密碼錯誤")
        self._fails.pop(key, None)
        return {k: v for k, v in acc.items() if k != "hash"}

    def account(self, email: str) -> dict | None:
        acc = self._accounts.get((email or "").strip().lower())
        return {k: v for k, v in acc.items() if k != "hash"} if acc else None
