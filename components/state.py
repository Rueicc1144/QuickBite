"""跨頁共用的狀態：使用者偏好的預設值、示範使用者、訂單服務。"""
import os

from services import catalog as cat
from services.admin import AdminService
from services.auth import ADMINS_CSV, AuthService
from services.filtering import DEFAULT_BUDGET, DEFAULT_KCAL_CAP, Prefs
from services.locations import DEFAULT_LOCATION_ID, resolve_location
from services.merchant import MerchantService
from services.orders import DEFAULT_DB, OrderService

# MVP 尚未做登入：顧客端固定為示範使用者「小葉」
DEMO_USER_ID = "u_demo"
DEMO_USER_NAME = "小葉"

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
    "gps": None,              # 使用「目前定位」時的座標，只存在使用者的瀏覽器
    "notify_stores": [],      # 「開店時通知我」的店家（示範版不會真的推播）
}

_DB = os.environ.get("QB_DB", DEFAULT_DB)
ORDERS = OrderService(_DB)
MERCHANT = MerchantService(_DB)
cat.set_overlay(MERCHANT)   # 顧客端即時看到店家後台的修改
ADMIN = AdminService(MERCHANT)
AUTH = AuthService(extra_lookup=MERCHANT.db_account)       # 店家：示範帳號＋審核通過後開通的帳號
ADMIN_AUTH = AuthService(ADMINS_CSV, role="admin")        # 平台管理員


def merged(prefs: dict | None) -> dict:
    return {**DEFAULT_PREFS, **(prefs or {})}


def to_prefs(prefs: dict | None) -> Prefs:
    return Prefs.from_dict(merged(prefs))


def location_of(prefs: dict | None) -> dict:
    m = merged(prefs)
    return resolve_location(m["loc"], m.get("gps"))
