"""模擬歷史資料：讓後台在 demo 時看起來已經運作一段時間（2026-12-20 定案）。

資料庫是空的時候，app.py 啟動時呼叫 seed_if_empty()，產生過去 30 天（含今天稍早）的：
- 合作店家（示範店家）的訂單：大多完成並附評價，少數拒單、逾時未接單、未取餐；
- 虛構顧客（user_id 以 sim_ 開頭，沒有帳號、不能登入）與示範顧客小葉的幾筆歷史訂單；
- 刻意做出的「需要處理」情境：便當 F 店拒單率偏高、沙拉 G 店近 7 日逾時未接單、待處理的標註回報；
- 入駐申請（逾期未審、待補件、已退回）與對應的操作紀錄。

做法是用服務層在「過去的時間點」實際走一遍下單、付款、接單、製作、核銷，
所以取餐碼、狀態紀錄與逾時規則都跟真實操作一致。訂單先在記憶體資料庫模擬，最後一次寫入。
不會改動任何餐點的過敏原標註（回報只做「確認無誤結案」或留著待處理），也不會新增店家。
所有模擬資料都是虛構的；畫面上不另外標示（見 CLAUDE.md 第 3 節第 6 條），報告時口頭說明。
環境變數 QB_SEED=0 可以關閉，用來展示全新狀態。
"""
from __future__ import annotations

import contextlib
import csv
import copy
import random
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import catalog as cat
from .admin import AdminService
from .merchant import MerchantService
from .orders import OrderError, OrderService

DAYS = 30                       # 模擬天數（含今天）
SIM_PREFIX = "sim_"             # 虛構顧客的 user_id 前綴
DEMO_USER = "u_demo"            # 示範顧客小葉
RNG_SEED = 20261220             # 固定亂數種子：每次重置後產生的資料都一樣
HIGH_REJECT_STORE = "M06"       # 便當 F 店：拒單率偏高（店家忙碌）
TIMEOUT_STORE = "M07"           # 沙拉 G 店：近 7 日有逾時未接單
ADMINS_CSV = Path(__file__).resolve().parent.parent / "data" / "demo_admins.csv"

# 虛構顧客：(user_id, 過敏原)。過敏原只用來避開「含有」的餐點與產生過敏備註。
SIM_CUSTOMERS = [(f"{SIM_PREFIX}c{i:02d}", allergens) for i, allergens in enumerate(
    [["crustacean"], [], [], ["milk"], [], ["nuts"], [], [], ["crustacean", "fish"], [],
     [], ["egg"], [], [], ["gluten"], [], [], ["crustacean"], [], []], start=1)]
COMMENTS = {5: ["很好吃，份量剛好", "取餐很順，下次再訂", "醬汁不會太鹹，喜歡", "雞胸很嫩", ""],
            4: ["整體不錯", "菜色可以再多一點", "好吃，價格合理", ""],
            3: ["普通", "這次飯有點少", ""],
            2: ["這次口味偏鹹", "配菜有點冷掉"],
            1: ["跟上次差很多"]}
WEEKDAY_ORDERS = {"M01": (4, 7), "M02": (3, 6), "M04": (3, 6), "M05": (3, 7), "M06": (4, 8), "M07": (2, 5)}
WEEKEND_ORDERS = (0, 2)


class _Clock:
    def __init__(self, t: datetime):
        self.t = t

    def __call__(self) -> datetime:
        return self.t


@contextlib.contextmanager
def _cached_catalog():
    """模擬期間目錄不會變：暫時把目錄查詢的結果記起來（每次查詢都要重算 pandas，600 筆訂單會很慢）。"""
    originals = {name: getattr(cat, name) for name in ("get_dish", "get_store", "store_dishes", "list_stores")}
    caches = {name: {} for name in originals}

    def wrap(name):
        def f(*args):
            if args not in caches[name]:
                caches[name][args] = originals[name](*args)
            return copy.deepcopy(caches[name][args])
        return f

    for name in originals:
        setattr(cat, name, wrap(name))
    try:
        yield
    finally:
        for name, fn in originals.items():
            setattr(cat, name, fn)


def _is_empty(db_path: str) -> bool:
    if not Path(db_path).exists():
        return True
    with sqlite3.connect(db_path) as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("orders", "merchant_applications", "allergen_reports", "audit_logs"):
            if t in tables and c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]:
                return False
    return True


def _admin_actor() -> str:
    try:
        with open(ADMINS_CSV, encoding="utf-8") as f:
            r = next(csv.DictReader(f))
        return f"{r['name']}（{r['email']}）"
    except (OSError, StopIteration, KeyError):
        return "平台審核員"


def _safe_dishes(store_id: str, allergens: list[str]) -> list[dict]:
    out = []
    for d in cat.store_dishes(store_id):
        if not d.get("available", True):
            continue
        if any(d.get(f"allergen_{a}") == cat.CONTAINS for a in allergens):
            continue
        out.append(d)
    return out


def _lunch_times(rng: random.Random, day: date, n: int) -> list[datetime]:
    """午餐時段（10:30–13:30）的下單時間，排序後回傳。"""
    start = datetime.combine(day, time(10, 30))
    return sorted(start + timedelta(minutes=rng.randint(0, 180)) for _ in range(n))


def _scenario(rng: random.Random, t: datetime) -> dict:
    x = rng.random()
    if x < 0.75:
        return {"scenario": "個人外帶"}
    if x < 0.9:
        arrive = (t + timedelta(minutes=30)).replace(second=0)
        arrive = arrive.replace(minute=(arrive.minute // 15) * 15)
        return {"scenario": "商務內用", "arrival_time": arrive.strftime("%H:%M"), "party_size": rng.randint(2, 4)}
    return {"scenario": "送至客戶處", "address": rng.choice(
        ["高雄市苓雅區四維三路", "高雄市新興區中正三路", "高雄市前金區成功一路"])}


def _simulate_orders(rng: random.Random, now: datetime) -> sqlite3.Connection:
    """在記憶體資料庫裡依時間順序走完每一筆訂單，回傳該連線（之後整批複製到檔案資料庫）。"""
    clock = _Clock(now)
    svc = OrderService(":memory:", now=clock)
    partners = [s["store_id"] for s in cat.list_stores()
                if s.get("is_demo") and s.get("is_partner") and s["store_id"] in WEEKDAY_ORDERS]
    first_day = now.date() - timedelta(days=DAYS - 1)
    timeout_days = {now.date() - timedelta(days=k) for k in (1, 4, 6)}   # 沙拉 G 店近 7 日逾時 3 筆

    plan = []   # (下單時間, 店家, 顧客, 過敏原, 特殊結果)
    for k in range(DAYS):
        day = first_day + timedelta(days=k)
        for sid in partners:
            lo, hi = WEEKDAY_ORDERS[sid] if day.weekday() < 5 else WEEKEND_ORDERS
            times = _lunch_times(rng, day, rng.randint(lo, hi))
            if day == now.date():   # 今天：只放到目前時間 45 分鐘前，而且都已經結束
                times = [t for t in times if t <= now - timedelta(minutes=45)]
            for i, t in enumerate(times):
                uid, allergens = rng.choice(SIM_CUSTOMERS)
                outcome = None
                if sid == TIMEOUT_STORE and day in timeout_days and i == 0:
                    outcome = "timeout"
                plan.append((t, sid, uid, allergens, outcome))
    # 小葉的歷史訂單（甲殼類過敏，挑不含甲殼類的餐點）
    for days_ago, sid in ((19, "M01"), (12, "M02"), (8, "M05"), (3, "M04")):
        day = now.date() - timedelta(days=days_ago)
        if day >= first_day:
            plan.append((datetime.combine(day, time(12, rng.randint(0, 40))), sid, DEMO_USER, ["crustacean"], "demo"))
    plan.sort(key=lambda p: p[0])

    for t, sid, uid, allergens, outcome in plan:
        dishes = _safe_dishes(sid, allergens)
        if not dishes:
            continue
        clock.t = t
        dish = rng.choice(dishes)
        qty = 1 if rng.random() < 0.85 else 2
        try:
            o = svc.create(uid, sid, [{"dish_id": dish["dish_id"], "qty": qty}], user_allergens=allergens,
                           payment_method=rng.choice(["Apple Pay", "LINE Pay", "信用卡"]), **_scenario(rng, t))
            oid = o["order_id"]
            clock.t = t + timedelta(seconds=rng.randint(20, 90))
            svc.pay(oid)
        except OrderError:
            continue

        if outcome == "timeout":                       # 店家 5 分鐘內沒接單 → 自動拒單退款
            clock.t += timedelta(minutes=6)
            svc.sweep()
            continue
        reject_p = 0.3 if sid == HIGH_REJECT_STORE else 0.03
        if outcome != "demo" and rng.random() < reject_p:
            clock.t += timedelta(minutes=rng.randint(1, 4))
            reason = "店家忙碌" if sid == HIGH_REJECT_STORE and rng.random() < 0.7 else rng.choice(
                ["餐點售完", "店家忙碌", "已打烊"])
            svc.reject(oid, sid, reason)
            continue
        clock.t += timedelta(minutes=rng.randint(1, 3))
        svc.accept(oid, sid)
        clock.t += timedelta(minutes=rng.randint(1, 4))
        svc.mark_preparing(oid, sid)
        clock.t += timedelta(minutes=rng.randint(8, 18))
        svc.mark_ready(oid, sid)
        if outcome != "demo" and rng.random() < 0.02:   # 未取餐（不退款）
            clock.t += timedelta(minutes=31)
            svc.sweep()
            continue
        clock.t += timedelta(minutes=rng.randint(3, 20))
        if o["scenario"] == "送至客戶處":
            svc._transition(oid, "delivering", "completed")
        else:
            svc.redeem(sid, svc.get(oid)["pickup_code"])
        if outcome == "demo" or rng.random() < 0.55:      # 大部分顧客會留評價
            clock.t += timedelta(minutes=rng.randint(20, 120))
            base = float(cat.get_store(sid).get("rating") or 4.3)
            rating = max(1, min(5, round(rng.gauss(base, 0.7))))
            ok = None if rng.random() < 0.1 else (rng.random() > 0.03)
            svc.submit_review(oid, uid, rating, rng.choice(COMMENTS[rating]), ok)

    clock.t = now
    svc.sweep()
    return svc._mem


def _copy_orders(mem: sqlite3.Connection, db_path: str) -> int:
    OrderService(db_path)   # 確保檔案資料庫的資料表與欄位都已建立
    with sqlite3.connect(db_path) as dst:
        for table in ("orders", "order_items", "order_status_history", "reviews"):
            cols = [r[1] for r in mem.execute(f"PRAGMA table_info({table})")]
            rows = mem.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            dst.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                            [tuple(r) for r in rows])
        return dst.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


def _seed_back_office(rng: random.Random, db_path: str, now: datetime) -> None:
    """入駐申請、標註回報與操作紀錄（寫在檔案資料庫，時間用模擬時鐘）。"""
    clock = _Clock(now)
    merchant = MerchantService(db_path, now=clock)
    admin = AdminService(merchant, now=clock)
    who = _admin_actor()
    today = now.date()

    def at(days_ago: int, hh: int, mm: int = 0) -> datetime:
        return datetime.combine(today - timedelta(days=days_ago), time(hh, mm))

    def login(days_ago: int, hh: int):
        clock.t = at(days_ago, hh, rng.randint(0, 50))
        with admin._conn() as c:
            admin.log(c, who, "登入管理後台", "-")

    base = {"kind": "健康餐／輕食", "license_file": "營業登記.pdf", "photo_file": "", "menu_mode": "我自己上傳／填寫",
            "agree_data": True, "agree_allergen": True, "agree_terms": True}
    apps = [  # (幾天前送出, 表單, 後續處理)
        (21, {"name": "晨光便當", "tax_id": "24681357", "owner": "林小姐", "phone": "07-2223333",
              "email": "morning@example.test", "address": "高雄市新興區民生一路", "kind": "便當"},
         ("reject", 19, "店家地址不在目前服務範圍（新興・苓雅一帶以外），歡迎服務範圍擴大後再申請")),
        (9, {"name": "綠盒子輕食", "tax_id": "13572468", "owner": "陳先生", "phone": "07-3334444",
             "email": "greenbox@example.test", "address": "高雄市苓雅區光華一路"},
         ("docs", 7, "營業登記證明影像不清楚，請重新上傳")),
        (6, {"name": "暖胃湯品", "tax_id": "11223344", "owner": "王小姐", "phone": "07-5556666",
             "email": "warmsoup@example.test", "address": "高雄市苓雅區四維四路", "kind": "其他"}, None),
        (1, {"name": "蛋白質實驗室", "tax_id": "55667788", "owner": "張先生", "phone": "07-7778888",
             "email": "proteinlab@example.test", "address": "高雄市新興區中山一路"}, None),
    ]
    for days_ago, form, action in apps:
        clock.t = at(days_ago, 15, rng.randint(0, 59))
        app_id = merchant.submit_application({**base, **form})
        if action:
            kind, d, note = action
            login(d, 10)
            clock.t = at(d, 10, 55)
            (admin.reject if kind == "reject" else admin.request_docs)(app_id, who, note)

    # 標註回報：過去的已「確認無誤結案」（不改標註）；最近兩筆留著待處理
    for days_ago, dish_id, allergen, desc, handle in (
            (16, "MD10", "egg", "醬汁看起來像有加蛋", True),
            (11, "MD20", "egg", "豆腐表面好像有裹蛋液", True),
            (2, "MD11", "egg", "魚排的麵衣好像有沾蛋液", False),
            (1, "MD26", "soy", "鷹嘴豆泥吃起來像有加味噌", False)):
        if cat.get_dish(dish_id) is None:
            continue
        clock.t = at(days_ago, 13, rng.randint(0, 59))
        admin.submit_report(dish_id, allergen, desc)
        if handle:
            login(days_ago - 1, 9)
            clock.t = at(days_ago - 1, 9, 45)
            admin.handle_report(dish_id, allergen, "dismiss", who)
    for d in (14, 5, 3):
        login(d, 17)

    # 操作紀錄依寫入順序顯示：模擬時是分批寫的，這裡改成依時間先後重新編號（只在建立初始資料時做一次）
    with sqlite3.connect(db_path) as c:
        rows = c.execute("SELECT actor, action, target, detail, at FROM audit_logs ORDER BY at, log_id").fetchall()
        c.execute("DELETE FROM audit_logs")
        c.executemany("INSERT INTO audit_logs (actor, action, target, detail, at) VALUES (?,?,?,?,?)", rows)


def seed_if_empty(db_path: str | Path, now: datetime | None = None) -> dict | None:
    """資料庫沒有任何訂單、申請、回報與操作紀錄時，產生模擬歷史資料。已有資料就不動。"""
    db_path = str(db_path)
    if not _is_empty(db_path):
        return None
    now = (now or datetime.now()).replace(microsecond=0)
    rng = random.Random(RNG_SEED)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _cached_catalog():
        mem = _simulate_orders(rng, now)
    n = _copy_orders(mem, db_path)
    _seed_back_office(rng, db_path, now)
    return {"orders": n}
