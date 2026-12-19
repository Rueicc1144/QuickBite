"""載入 CSV、合併真實與示範資料、查詢店家與餐點（system-design 6-3 catalog）。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 過敏原固定 8 項，順序與 dishes.csv 欄位一致
ALLERGENS: list[tuple[str, str]] = [
    ("crustacean", "甲殼類"),
    ("fish", "魚"),
    ("egg", "蛋"),
    ("nuts", "堅果"),
    ("gluten", "麩質"),
    ("milk", "乳製品"),
    ("soy", "大豆"),
    ("sesame", "芝麻"),
]
ALLERGEN_LABEL = dict(ALLERGENS)
ALLERGEN_KEYS = [k for k, _ in ALLERGENS]

FREE, CONTAINS, UNKNOWN = "不含", "含有", "未確認"
TRI_STATE = {FREE, CONTAINS, UNKNOWN}

PARTNER = "合作店家"
NUTRITION_COLS = ["kcal", "protein_g", "carb_g", "fat_g"]


def normalize_allergen(value) -> str:
    """只接受三態；空白或其他任何值（含資料錯誤）一律視為「未確認」，不能當成安全。"""
    if isinstance(value, str) and value.strip() in TRI_STATE:
        return value.strip()
    return UNKNOWN


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def load_stores(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    real = _read(data_dir / "stores.csv").assign(is_demo="0")
    demo = _read(data_dir / "demo_stores.csv")
    df = pd.concat([real, demo], ignore_index=True)
    df["is_demo"] = df["is_demo"].replace("", "0").astype(int).astype(bool)
    for col in ("lat", "lng", "rating"):
        df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")
    df["is_partner"] = df["store_type"].str.strip() == PARTNER
    return df.set_index("store_id", drop=False)


def load_dishes(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    real = _read(data_dir / "dishes.csv").assign(is_demo="0")
    demo = _read(data_dir / "demo_dishes.csv")
    df = pd.concat([real, demo], ignore_index=True)
    df["is_demo"] = df["is_demo"].replace("", "0").astype(int).astype(bool)
    df["price_twd"] = pd.to_numeric(df["price_twd"], errors="coerce")
    for col in NUTRITION_COLS:
        df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")
    # 熱量與蛋白質都有數字才算「有營養標示」（飲食目標靠這兩項）；
    # 脂肪、碳水個別缺值時畫面顯示「—」，不估算（例如 Woopen 未標脂肪）
    df["has_nutrition"] = df[["kcal", "protein_g"]].notna().all(axis=1)
    for key in ALLERGEN_KEYS:
        df[f"allergen_{key}"] = df[f"allergen_{key}"].map(normalize_allergen)
    df["cross_contact"] = df["cross_contact"].str.strip().replace("", UNKNOWN)
    return df.set_index("dish_id", drop=False)


@lru_cache(maxsize=1)
def catalog() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(stores, dishes)：CSV 原始資料，載入後快取在記憶體。"""
    return load_stores(), load_dishes()


# 店家後台的修改（餐點、標註、接單設定）存在資料庫，由 services.merchant 註冊進來
OVERLAY = None


def set_overlay(overlay) -> None:
    global OVERLAY
    OVERLAY = overlay


def with_defaults(stores: pd.DataFrame, dishes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    stores, dishes = stores.copy(), dishes.copy()
    stores["accepting"] = True
    stores["suspended"] = False   # 平台暫停合作
    stores["phone"] = ""
    dishes["available"] = True
    dishes["sold_out"] = False
    dishes["description"] = ""
    dishes["store_confirmed_on"] = None
    return stores, dishes


def finalize_dishes(dishes: pd.DataFrame) -> pd.DataFrame:
    """修改後重新計算衍生欄位，並確保過敏原只有三態。"""
    for col in NUTRITION_COLS + ["price_twd"]:
        dishes[col] = pd.to_numeric(dishes[col], errors="coerce")
    dishes["has_nutrition"] = dishes[["kcal", "protein_g"]].notna().all(axis=1)
    for key in ALLERGEN_KEYS:
        dishes[f"allergen_{key}"] = dishes[f"allergen_{key}"].map(normalize_allergen)
    dishes["cross_contact"] = dishes["cross_contact"].fillna("").astype(str).str.strip().replace("", UNKNOWN)
    return dishes


def current() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(stores, dishes)：CSV 資料加上店家後台的修改。顧客端與下單都用這份。"""
    stores, dishes = with_defaults(*catalog())
    if OVERLAY is not None:
        stores, dishes = OVERLAY.apply(stores, dishes)
        dishes = finalize_dishes(dishes)
    return stores, dishes


def dishes_with_store(stores: pd.DataFrame | None = None, dishes: pd.DataFrame | None = None) -> pd.DataFrame:
    """餐點併上店家欄位（店名、類型、座標、星等、是否接單中）。"""
    if stores is None or dishes is None:
        stores, dishes = current()
    cols = ["store_id", "name", "district", "address", "lat", "lng", "rating",
            "rating_source", "store_type", "is_partner", "source_url", "accepting", "suspended"]
    s = stores[cols].rename(columns={"name": "store_name", "source_url": "store_source_url"}).reset_index(drop=True)
    merged = dishes.reset_index(drop=True).merge(s, on="store_id", how="left")
    return merged.set_index("dish_id", drop=False)


def get_dish(dish_id: str) -> dict | None:
    df = dishes_with_store()
    if dish_id not in df.index:
        return None
    return df.loc[dish_id].to_dict()


def get_store(store_id: str) -> dict | None:
    stores, _ = current()
    if store_id not in stores.index:
        return None
    return stores.loc[store_id].to_dict()


def list_stores() -> list[dict]:
    stores, _ = current()
    return stores.to_dict("records")


def store_dishes(store_id: str) -> list[dict]:
    """某店家的所有餐點（含下架、售完），店家後台用。"""
    _, dishes = current()
    return dishes[dishes["store_id"] == store_id].to_dict("records")
