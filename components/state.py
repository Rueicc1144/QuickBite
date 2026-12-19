"""跨頁共用的狀態：使用者偏好的預設值、示範使用者、訂單服務。"""
import os

from services import catalog as cat
from services.auth import AuthService
from services.filtering import DEFAULT_BUDGET, DEFAULT_KCAL_CAP, Prefs
from services.locations import DEFAULT_LOCATION_ID, get_location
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
}

_DB = os.environ.get("QB_DB", DEFAULT_DB)
ORDERS = OrderService(_DB)
MERCHANT = MerchantService(_DB)
cat.set_overlay(MERCHANT)   # 顧客端即時看到店家後台的修改
AUTH = AuthService()


def merged(prefs: dict | None) -> dict:
    return {**DEFAULT_PREFS, **(prefs or {})}


def to_prefs(prefs: dict | None) -> Prefs:
    return Prefs.from_dict(merged(prefs))


def location_of(prefs: dict | None) -> dict:
    return get_location(merged(prefs)["loc"])
