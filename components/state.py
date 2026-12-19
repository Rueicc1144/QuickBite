"""跨頁共用的狀態：使用者偏好的預設值、示範使用者、訂單服務。"""
import os
import secrets

import flask

from services import catalog as cat
from services.admin import AdminService, PlatformStats
from services.auth import ADMINS_CSV, AuthService
from services.customers import CustomerService
from services.filtering import DEFAULT_BUDGET, DEFAULT_KCAL_CAP, Prefs
from services.locations import DEFAULT_LOCATION_ID, resolve_location
from services.merchant import MerchantService
from services.orders import DEFAULT_DB, OrderService

# 示範顧客「小葉」的 user_id（帳號在 data/demo_customers.csv）
DEMO_USER_ID = "u_demo"

DEFAULT_PREFS = {
    "onboarded": False,
    "allergens": [],
    "strict": False,
    "budget": DEFAULT_BUDGET,
    "goal": "不限",
    "kcal_cap": DEFAULT_KCAL_CAP,
    "show_unlabeled": False,
    "sort": "推薦",
    "loc": DEFAULT_LOCATION_ID,
    "include_real": False,
    "favorites": [],          # 收藏的店家（B07）
    "favorites_only": False,  # 篩選面板「只看收藏店家」
    "recent_searches": [],    # 最近搜尋（C06），只存在使用者的瀏覽器與帳號
    "gps": None,              # 使用「目前定位」時的座標，只存在使用者的瀏覽器
    "notify_stores": [],      # 「開店時通知我」的店家（示範版不會真的推播）
}

_DB = os.environ.get("QB_DB", DEFAULT_DB)
ORDERS = OrderService(_DB)
MERCHANT = MerchantService(_DB)
cat.set_overlay(MERCHANT)   # 顧客端即時看到店家後台的修改
ADMIN = AdminService(MERCHANT)
PLATFORM = PlatformStats(ADMIN, ORDERS)
AUTH = AuthService(extra_lookup=MERCHANT.db_account)       # 店家：示範帳號＋審核通過後開通的帳號
ADMIN_AUTH = AuthService(ADMINS_CSV, role="admin")        # 平台管理員
CUSTOMERS = CustomerService(_DB)
# 取餐 QR 的簽章金鑰：讀 .env 的 QB_SECRET_KEY；沒設定時每次啟動隨機產生（重啟後舊 QR 失效，顧客重新整理即可）
PICKUP_KEY = (os.environ.get("QB_SECRET_KEY") or secrets.token_hex(32)).encode("utf-8")


def current_user() -> dict | None:
    """登入中的顧客（Session）；訪客回傳 None。"""
    try:
        return flask.session.get("customer")
    except RuntimeError:  # 不在請求中
        return None


def current_user_id() -> str | None:
    u = current_user()
    return u["user_id"] if u else None


def merged(prefs: dict | None) -> dict:
    return {**DEFAULT_PREFS, **(prefs or {})}


def to_prefs(prefs: dict | None) -> Prefs:
    return Prefs.from_dict(merged(prefs))


def location_of(prefs: dict | None) -> dict:
    m = merged(prefs)
    return resolve_location(m["loc"], m.get("gps"))
