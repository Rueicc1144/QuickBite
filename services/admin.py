"""平台管理後台：入駐審核、合作店家管理、過敏原標註回報、操作紀錄（system-design 3-9、8-2）。

所有決定都寫入操作紀錄（audit_logs）。資料存在與 MerchantService 相同的資料庫。
"""
from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timedelta

from . import catalog as cat
from .auth import hash_password
from .merchant import MerchantService
from .orders import ACTIVE, TIMEOUT_REASON, OrderError

APP_STATUS_LABEL = {"reviewing": "待審核", "need_docs": "待補件", "approved": "已通過", "rejected": "已退回"}
CHECKLIST = [
    "營業登記上的店名與統編和申請一致",
    "地址與定位相符",
    "店面照片與店名相符",
    "已勾選合作條款與過敏原責任聲明",
]
OVERDUE_WORKDAYS = 3          # 超過此工作天數未處理標紅【假設】
SUSPEND_REASONS = ["過敏原標註不實", "客訴過多", "店家要求暫停", "其他"]
REPORT_STATUS_LABEL = {"open": "待處理", "store_review": "處理中（等店家複核）", "resolved": "已處理"}


def workdays_between(start: date, end: date) -> int:
    days, d = 0, start
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days += 1
    return days


class AdminService:
    def __init__(self, merchant: MerchantService, now=datetime.now):
        self.m = merchant
        self._now = now

    def _conn(self):
        return self.m._conn()

    def _ts(self):
        return self._now().isoformat(timespec="seconds")

    def log(self, c, actor: str, action: str, target: str, detail: str = "") -> None:
        c.execute("INSERT INTO audit_logs (actor, action, target, detail, at) VALUES (?,?,?,?,?)",
                  (actor, action, target, detail, self._ts()))

    # ---------- A1、A2 入駐審核 ----------
    def list_applications(self, status: str | None = None, q: str | None = None) -> list[dict]:
        with self._conn() as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM merchant_applications ORDER BY created_at, app_id")]
        today = self._now().date()
        out = []
        for r in rows:
            r["data"] = json.loads(r["data"])
            r["status_label"] = APP_STATUS_LABEL[r["status"]]
            waited = workdays_between(date.fromisoformat(r["created_at"][:10]), today)
            r["overdue"] = r["status"] == "reviewing" and waited > OVERDUE_WORKDAYS
            if status and r["status"] != status:
                continue
            if q and q.strip() not in r["data"].get("name", "") and q.strip() not in r["data"].get("tax_id", ""):
                continue
            out.append(r)
        return out

    def application_summary(self) -> dict:
        apps = self.list_applications()
        month = self._now().strftime("%Y-%m")
        decided = [a for a in apps if a.get("decided_at") and a["status"] in ("approved", "rejected")]
        days = [(datetime.fromisoformat(a["decided_at"]) - datetime.fromisoformat(a["created_at"])).total_seconds()
                / 86400 for a in decided]
        return {
            "reviewing": sum(a["status"] == "reviewing" for a in apps),
            "need_docs": sum(a["status"] == "need_docs" for a in apps),
            "approved_month": sum(a["status"] == "approved" and (a.get("decided_at") or "")[:7] == month for a in apps),
            "avg_days": round(sum(days) / len(days), 1) if days else None,
            "counts": {s: sum(a["status"] == s for a in apps) for s in APP_STATUS_LABEL},
        }

    def get_application(self, app_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM merchant_applications WHERE app_id=?", (app_id,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"])
        d["status_label"] = APP_STATUS_LABEL[d["status"]]
        return d

    def _decidable(self, app_id):
        a = self.get_application(app_id)
        if a is None:
            raise OrderError("VALIDATION_FAILED", "申請不存在")
        if a["status"] not in ("reviewing", "need_docs"):
            raise OrderError("VALIDATION_FAILED", f"這筆申請已{a['status_label']}，不能再變更")
        return a

    def _next_store_id(self) -> str:
        stores, _ = cat.current()
        nums = [int(str(i)[1:]) for i in stores.index if str(i).startswith("M") and str(i)[1:].isdigit()]
        return f"M{max(nums, default=0) + 1:02d}"

    def approve(self, app_id: str, admin: str, checklist: list[str], note: str = "") -> dict:
        """通過並開通：新增合作店家、產生開通連結（示範版不寄信，顯示在申請進度頁）。"""
        a = self._decidable(app_id)
        if set(checklist or []) != set(CHECKLIST):
            raise OrderError("VALIDATION_FAILED", "請完成審核檢查表的全部 4 項")
        f = a["data"]
        store_id = self._next_store_id()
        store = {
            "store_id": store_id, "name": f["name"], "district": "", "address": f["address"],
            "lat": None, "lng": None, "rating": None, "rating_source": "尚無評價", "store_type": cat.PARTNER,
            "source_url": "", "source_note": f"由入駐申請 {app_id} 開通（示範）；座標待補",
            "captured_on": self._now().date().isoformat(), "is_demo": True,
            "accepting": True, "suspended": False, "phone": f.get("phone", ""),
        }
        token = secrets.token_urlsafe(16)
        ts = self._ts()
        with self._conn() as c:
            c.execute("INSERT INTO extra_stores VALUES (?,?,?)", (store_id, json.dumps(store, ensure_ascii=False), ts))
            c.execute("INSERT INTO activation_tokens VALUES (?,?,?,?,?,0,?)",
                      (token, app_id, a["email"], store_id, f.get("owner", ""), ts))
            c.execute("UPDATE merchant_applications SET status='approved', step=4, note=?, decided_at=? WHERE app_id=?",
                      (note or "", ts, app_id))
            self.log(c, admin, "通過入駐申請", app_id, f"開通店家 {store_id} {f['name']}")
        return {"store_id": store_id, "token": token}

    def request_docs(self, app_id: str, admin: str, note: str) -> None:
        self._decidable(app_id)
        if not (note or "").strip():
            raise OrderError("VALIDATION_FAILED", "請填寫補件原因，會顯示給店家")
        with self._conn() as c:
            c.execute("UPDATE merchant_applications SET status='need_docs', step=1, note=? WHERE app_id=?",
                      (note.strip(), app_id))
            self.log(c, admin, "要求補件", app_id, note.strip())

    def reject(self, app_id: str, admin: str, note: str) -> None:
        self._decidable(app_id)
        if not (note or "").strip():
            raise OrderError("VALIDATION_FAILED", "請填寫退回原因，會顯示給店家")
        with self._conn() as c:
            c.execute("UPDATE merchant_applications SET status='rejected', note=?, decided_at=? WHERE app_id=?",
                      (note.strip(), self._ts(), app_id))
            self.log(c, admin, "退回入駐申請", app_id, note.strip())

    def activation_for(self, app_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM activation_tokens WHERE app_id=?", (app_id,)).fetchone()
        return dict(r) if r else None

    def activate(self, token: str, password: str) -> dict:
        """店家用開通連結設定密碼，建立後台帳號。連結只能用一次。"""
        with self._conn() as c:
            t = c.execute("SELECT * FROM activation_tokens WHERE token=?", (token or "",)).fetchone()
            if t is None:
                raise OrderError("VALIDATION_FAILED", "開通連結無效")
            if t["used"]:
                raise OrderError("VALIDATION_FAILED", "這個開通連結已使用過，請直接登入")
            h = hash_password(password)
            c.execute("INSERT OR REPLACE INTO merchant_accounts VALUES (?,?,?,?,?)",
                      (t["email"], t["store_id"], t["manager_name"] or "店長", h, self._ts()))
            c.execute("UPDATE activation_tokens SET used=1 WHERE token=?", (token,))
            self.log(c, t["email"], "開通店家帳號", t["store_id"])
        return {"email": t["email"], "store_id": t["store_id"]}

    # ---------- A3 合作店家 ----------
    def partners(self, orders_by_store) -> list[dict]:
        """合作店家列表。orders_by_store：store_id → 訂單列表（由 OrderService 提供）。"""
        month = self._now().strftime("%Y-%m")
        out = []
        for s in cat.list_stores():
            if not s["is_partner"]:
                continue
            dishes = cat.store_dishes(s["store_id"])
            cells = len(dishes) * len(cat.ALLERGEN_KEYS)
            known = sum(d[f"allergen_{k}"] != cat.UNKNOWN for d in dishes for k in cat.ALLERGEN_KEYS)
            orders = orders_by_store(s["store_id"])
            out.append({
                "store_id": s["store_id"], "name": s["name"], "suspended": bool(s.get("suspended")),
                "completeness": round(100 * known / cells) if cells else None,
                "dish_count": len(dishes),
                "month_orders": sum(o["created_at"][:7] == month and o["status"] != "pending_payment" for o in orders),
                "active_orders": sum(o["status"] in ACTIVE for o in orders),
                "status": self.m.platform_status(s["store_id"]),
            })
        return out

    def suspend(self, store_id: str, admin: str, reason: str, note: str, active_orders: int) -> None:
        if reason not in SUSPEND_REASONS:
            raise OrderError("VALIDATION_FAILED", "請選擇暫停原因")
        if active_orders:
            raise OrderError("VALIDATION_FAILED", f"這家店還有 {active_orders} 筆進行中的訂單，請先處理完再暫停")
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO store_status VALUES (?,?,?,?,?)",
                      (store_id, "suspended", reason, (note or "").strip(), self._ts()))
            self.log(c, admin, "暫停合作", store_id, f"{reason}｜{(note or '').strip()}")

    def resume(self, store_id: str, admin: str) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO store_status VALUES (?,?,?,?,?)",
                      (store_id, "active", "", "", self._ts()))
            self.log(c, admin, "恢復合作", store_id)

    # ---------- A4 標註回報（顧客 D08 送出） ----------
    def submit_report(self, dish_id: str, allergen: str, description: str = "") -> int:
        d = cat.get_dish(dish_id)
        if d is None:
            raise OrderError("VALIDATION_FAILED", "餐點不存在")
        if allergen not in cat.ALLERGEN_LABEL and allergen != "cross_contact":
            raise OrderError("VALIDATION_FAILED", "請選擇有疑問的過敏原")
        state = d["cross_contact"] if allergen == "cross_contact" else d[f"allergen_{allergen}"]
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO allergen_reports (dish_id, store_id, allergen, labeled_state, description, status,"
                " created_at) VALUES (?,?,?,?,?,?,?)",
                (dish_id, d["store_id"], allergen, state, (description or "").strip()[:300], "open", self._ts()))
            return cur.lastrowid

    def report_groups(self, status: str = "open") -> list[dict]:
        """依「餐點＋過敏原」彙整回報；「含有」「不含」被質疑的排前面。"""
        with self._conn() as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM allergen_reports WHERE status=? ORDER BY created_at",
                                               (status,))]
        groups: dict[tuple, dict] = {}
        for r in rows:
            g = groups.setdefault((r["dish_id"], r["allergen"]), {
                "dish_id": r["dish_id"], "store_id": r["store_id"], "allergen": r["allergen"],
                "labeled_state": r["labeled_state"], "count": 0, "descriptions": [], "status": status})
            g["count"] += 1
            if r["description"]:
                g["descriptions"].append(r["description"])
        for g in groups.values():
            d = cat.get_dish(g["dish_id"]) or {}
            s = cat.get_store(g["store_id"]) or {}
            g["dish_name"], g["store_name"] = d.get("name", g["dish_id"]), s.get("name", g["store_id"])
            g["allergen_label"] = "交叉接觸" if g["allergen"] == "cross_contact" else cat.ALLERGEN_LABEL[g["allergen"]]
            g["current_state"] = (d.get("cross_contact") if g["allergen"] == "cross_contact"
                                  else d.get(f"allergen_{g['allergen']}"))
            g["source"] = f"店家確認・{d['store_confirmed_on']}" if d.get("store_confirmed_on") \
                else f"團隊標註・{d.get('captured_on', '—')}"
        priority = {cat.CONTAINS: 0, cat.FREE: 0}
        return sorted(groups.values(), key=lambda g: (priority.get(g["labeled_state"], 1), -g["count"]))

    def report_counts(self) -> dict:
        with self._conn() as c:
            return {s: c.execute("SELECT COUNT(DISTINCT dish_id || allergen) FROM allergen_reports WHERE status=?",
                                 (s,)).fetchone()[0] for s in REPORT_STATUS_LABEL}

    def _set_allergen(self, dish_id: str, allergen: str, state: str) -> None:
        d = cat.get_dish(dish_id)
        fields = MerchantService.dish_fields(d)
        if allergen == "cross_contact":
            fields["cross_contact"] = "" if state == cat.UNKNOWN else state
        else:
            fields[f"allergen_{allergen}"] = state
        # 平台修改後一律回到未經店家確認的狀態
        self.m.save_dish(d["store_id"], dish_id, fields, confirmed=False)

    def handle_report(self, dish_id: str, allergen: str, action: str, admin: str, new_state: str | None = None) -> None:
        """action：downgrade（改為未確認並通知店家複核）、dismiss（確認無誤結案）、correct（更正標註並結案）。"""
        ts = self._ts()
        label = "交叉接觸" if allergen == "cross_contact" else cat.ALLERGEN_LABEL.get(allergen, allergen)
        if action == "downgrade":
            self._set_allergen(dish_id, allergen, cat.UNKNOWN)
            status, resolution = "store_review", "改為未確認，通知店家複核"
        elif action == "dismiss":
            status, resolution = "resolved", "確認標註無誤"
        elif action == "correct":
            if allergen != "cross_contact" and new_state not in cat.TRI_STATE:
                raise OrderError("VALIDATION_FAILED", "請選擇更正後的標註")
            self._set_allergen(dish_id, allergen, new_state)
            status, resolution = "resolved", f"更正為「{new_state}」"
        else:
            raise OrderError("VALIDATION_FAILED", "未知的處理方式")
        with self._conn() as c:
            c.execute("UPDATE allergen_reports SET status=?, resolution=?, resolved_at=? "
                      "WHERE dish_id=? AND allergen=? AND status IN ('open', 'store_review')",
                      (status, resolution, ts if status == "resolved" else None, dish_id, allergen))
            self.log(c, admin, "處理標註回報", dish_id, f"{label}：{resolution}")

    def store_reviewed(self, store_id: str, dish_id: str) -> None:
        """店家複核後（在 M5 儲存該餐點）結案。"""
        with self._conn() as c:
            c.execute("UPDATE allergen_reports SET status='resolved', resolution=resolution || '；店家已複核',"
                      " resolved_at=? WHERE dish_id=? AND store_id=? AND status='store_review'",
                      (self._ts(), dish_id, store_id))

    # ---------- 操作紀錄 ----------
    def audit(self, limit: int = 200) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM audit_logs ORDER BY log_id DESC LIMIT ?", (limit,))]


# ---------- 平台總覽（所有店家） ----------
# 「需要處理」的門檻【假設】
REJECT_RATE_ALERT = 0.2        # 拒單率（含逾時）≥ 20%
REJECT_MIN_ORDERS = 5          # 至少 5 筆訂單才計算拒單率，避免樣本太少
TIMEOUT_ALERT_7D = 2           # 近 7 日逾時自動退款 ≥ 2 筆
COMPLETENESS_ALERT = 80        # 合作店家過敏原標註完整度 < 80%
PAID_STATUSES = ("placed", "accepted", "preparing", "ready", "delivering", "completed", "no_show")


def _is_rejected(o) -> bool:
    return bool(o.get("reject_reason")) and o["status"] in ("rejected", "refunded")


def store_type_label(s: dict) -> str:
    if s["is_partner"]:
        return "合作店家"
    return "非合作（示範）" if s["is_demo"] else "真實店家（僅供參考）"


def coord_status(s: dict, overlap: set) -> str:
    lat = s.get("lat")
    if lat is None or lat != lat:
        return "缺座標"
    if s["store_id"] in overlap:
        return "與其他店家重疊"
    if "待人工抽查" in (s.get("source_note") or "") or "座標待補" in (s.get("source_note") or ""):
        return "待人工核對"
    return "正常"


class PlatformStats:
    """平台總覽的匯總計算。只產生店家層級的數字，不含任何顧客個資。"""

    def __init__(self, admin: AdminService, orders, now=datetime.now):
        self.a, self.orders, self._now = admin, orders, now

    def _open_reports(self) -> dict[str, int]:
        with self.a._conn() as c:
            return {r[0]: r[1] for r in c.execute(
                "SELECT store_id, COUNT(DISTINCT dish_id || allergen) FROM allergen_reports"
                " WHERE status IN ('open', 'store_review') GROUP BY store_id")}

    def store_rows(self) -> list[dict]:
        today = self._now().date()
        month = today.strftime("%Y-%m")
        week_start = (today - timedelta(days=6)).isoformat()
        stores = cat.list_stores()
        all_orders = self.orders.list_all()
        by_store: dict[str, list[dict]] = {}
        for o in all_orders:
            by_store.setdefault(o["store_id"], []).append(o)
        ratings = self.orders.ratings()
        reports = self._open_reports()
        coords: dict[tuple, list[str]] = {}
        for s in stores:
            if s.get("lat") == s.get("lat") and s.get("lat") is not None:
                coords.setdefault((round(s["lat"], 5), round(s["lng"], 5)), []).append(s["store_id"])
        overlap = {sid for ids in coords.values() if len(ids) > 1 for sid in ids}
        rows = []
        for s in stores:
            sid = s["store_id"]
            orders = [o for o in by_store.get(sid, []) if o["status"] != "pending_payment"]
            month_orders = [o for o in orders if o["created_at"][:7] == month]
            dishes = cat.store_dishes(sid)
            cells = len(dishes) * len(cat.ALLERGEN_KEYS)
            known = sum(d[f"allergen_{k}"] != cat.UNKNOWN for d in dishes for k in cat.ALLERGEN_KEYS)
            rejected = [o for o in month_orders if _is_rejected(o)]
            timeouts_7d = sum(1 for o in orders if o.get("reject_reason") == TIMEOUT_REASON
                              and o["created_at"][:10] >= week_start)
            avg, n_reviews = ratings.get(sid, (None, 0))
            suspended, accepting = bool(s.get("suspended")), bool(s.get("accepting", True))
            if not s["is_partner"]:
                status = "僅供參考"
            elif suspended:
                status = "平台暫停合作"
            elif not accepting:
                status = "今日暫停接單"
            else:
                status = "接單中"
            rows.append({
                "store_id": sid, "name": s["name"], "type": store_type_label(s), "is_partner": s["is_partner"],
                "is_demo": s["is_demo"], "status": status,
                "today_orders": sum(o["created_at"][:10] == today.isoformat() for o in orders),
                "month_orders": len(month_orders),
                "month_revenue": sum(o["total"] for o in month_orders if o["status"] in PAID_STATUSES),
                "reject_rate": round(len(rejected) / len(month_orders), 2) if len(month_orders) >= REJECT_MIN_ORDERS
                else None,
                "rejected": len(rejected), "timeouts_7d": timeouts_7d,
                "no_show": sum(o["status"] == "no_show" for o in month_orders),
                "waiting": sum(o["status"] == "placed" for o in orders),
                "rating": avg, "reviews": n_reviews, "source_rating": s.get("rating"),
                "dish_count": len(dishes),
                "completeness": round(100 * known / cells) if cells else None,
                "nutrition_pct": round(100 * sum(bool(d["has_nutrition"]) for d in dishes) / len(dishes))
                if dishes else None,
                "open_reports": reports.get(sid, 0),
                "coord": coord_status(s, overlap),
            })
        return rows

    @staticmethod
    def attention(rows: list[dict]) -> list[dict]:
        """需要平台處理的店家與原因。"""
        out = []
        for r in rows:
            reasons = []
            if r["reject_rate"] is not None and r["reject_rate"] >= REJECT_RATE_ALERT:
                reasons.append(f"本月拒單率 {round(r['reject_rate'] * 100)}%")
            if r["timeouts_7d"] >= TIMEOUT_ALERT_7D:
                reasons.append(f"近 7 日逾時未接單 {r['timeouts_7d']} 筆")
            if r["open_reports"]:
                reasons.append(f"待處理標註回報 {r['open_reports']} 項")
            if r["is_partner"] and r["completeness"] is not None and r["completeness"] < COMPLETENESS_ALERT:
                reasons.append(f"過敏原標註完整度 {r['completeness']}%")
            if r["coord"] != "正常":
                reasons.append(f"座標{r['coord']}")
            if reasons:
                out.append({"store_id": r["store_id"], "name": r["name"], "type": r["type"], "reasons": reasons})
        # 會影響食安與下單的排前面，座標問題排後面
        return sorted(out, key=lambda x: all(t.startswith("座標") for t in x["reasons"]))

    def summary(self, rows: list[dict]) -> dict:
        today = self._now().date()
        orders = [o for o in self.orders.list_all(since=(today - timedelta(days=6)).isoformat())
                  if o["status"] != "pending_payment"]
        todays = [o for o in orders if o["created_at"][:10] == today.isoformat()]
        partners = [r for r in rows if r["is_partner"]]
        apps = self.a.application_summary()
        days = [(today - timedelta(days=d)).isoformat() for d in range(6, -1, -1)]
        return {
            "partners": len(partners),
            "active": sum(r["status"] == "接單中" for r in partners),
            "paused": sum(r["status"] == "今日暫停接單" for r in partners),
            "suspended": sum(r["status"] == "平台暫停合作" for r in partners),
            "today_orders": len(todays),
            "today_revenue": sum(o["total"] for o in todays if o["status"] in PAID_STATUSES),
            "waiting": sum(o["status"] == "placed" for o in orders),
            "today_timeouts": sum(o.get("reject_reason") == TIMEOUT_REASON for o in todays),
            "today_no_show": sum(o["status"] == "no_show" for o in todays),
            "pending_apps": apps["reviewing"] + apps["need_docs"],
            "open_reports": self.a.report_counts()["open"],
            "trend": [(d[5:], sum(o["created_at"][:10] == d for o in orders)) for d in days],
        }

    def store_detail(self, store_id: str) -> dict | None:
        s = cat.get_store(store_id)
        if s is None:
            return None
        since = (self._now().date() - timedelta(days=29)).isoformat()
        orders = [o for o in self.orders.list_for_store(store_id) if o["created_at"][:10] >= since]
        dist: dict[str, int] = {}
        for o in orders:
            label = "店家拒單" if _is_rejected(o) else o["status_label"]
            dist[label] = dist.get(label, 0) + 1
        dish_ids = {d["dish_id"] for d in cat.store_dishes(store_id)}
        with self.a._conn() as c:
            reports = [dict(r) for r in c.execute(
                "SELECT dish_id, allergen, labeled_state, status, resolution, created_at FROM allergen_reports"
                " WHERE store_id=? ORDER BY created_at DESC LIMIT 20", (store_id,))]
        logs = [l for l in self.a.audit(500) if l["target"] == store_id or l["target"] in dish_ids][:20]
        return {"store": s, "status_dist": dist, "reports": reports, "logs": logs,
                "app": self._application_of(store_id)}

    def _application_of(self, store_id: str) -> str | None:
        with self.a._conn() as c:
            r = c.execute("SELECT app_id FROM activation_tokens WHERE store_id=?", (store_id,)).fetchone()
        return r[0] if r else None
