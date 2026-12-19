"""平台總覽：所有店家（合作、非合作、真實）的營運與資料狀況。

只顯示店家層級的匯總數字，不顯示個別顧客的姓名或聯絡方式。
此畫面不在 wireframe 內，依現有資料新增（2026-12-19）。
"""
import csv
import io

import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import admin_ui as aui
from components import merchant_ui as mui
from components import ui
from components.contact import contact_info
from components.state import PLATFORM
from services import catalog as cat
from services.admin import (COMPLETENESS_ALERT, REJECT_MIN_ORDERS, REJECT_RATE_ALERT, TIMEOUT_ALERT_7D)

dash.register_page(__name__, path="/admin", title="快行食客｜平台總覽")

TYPES = ["全部", "合作店家", "非合作（示範）", "真實店家（僅供參考）"]
STATUSES = ["全部", "接單中", "今日暫停接單", "平台暫停合作", "需要處理"]
COLUMNS = [("name", "店名"), ("type", "類型"), ("status", "狀態"), ("today_orders", "今日訂單"),
           ("month_orders", "本月訂單"), ("month_revenue", "本月營業額"), ("reject_rate", "拒單率"),
           ("no_show", "未取餐"), ("rating", "平台評價"), ("completeness", "標註完整度"),
           ("nutrition_pct", "營養標示"), ("open_reports", "待處理回報"), ("coord", "座標")]


def layout(**_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    tools = html.Div([html.Button("匯出店家總表", id="po-export", className="b", n_clicks=0),
                      dcc.Download(id="po-dl")])
    return aui.shell("overview", html.B("平台總覽", className="tb-title"), [
        dcc.Interval(id="po-poll", interval=15000),
        dcc.Store(id="po-selected"),
        html.Div(id="po-kpi", className="kp kp8"),
        html.Div([
            html.Div([html.B("近 7 日全平台訂單"), html.Div(id="po-trend")], className="pn"),
            html.Div([html.B("需要處理的店家"), html.Div(id="po-attention", className="stack")], className="pn"),
        ], className="g11"),
        html.Div(id="po-detail"),
        html.Div([
            html.Div([html.B("所有店家", style={"fontSize": "16px"}),
                      dcc.Input(id="po-q", placeholder="搜尋店名", className="f input", debounce=True,
                                style={"width": "200px"})], className="fl"),
            html.Div([ui.segmented("po-type", TYPES, "全部"), ui.segmented("po-status", STATUSES, "全部")],
                     className="stack"),
            html.Div(id="po-table", className="table-scroll"),
            html.Div(f"「需要處理」的條件【假設】：本月拒單率 ≥ {int(REJECT_RATE_ALERT * 100)}%（至少 {REJECT_MIN_ORDERS} 筆訂單才計算）、"
                     f"近 7 日逾時未接單 ≥ {TIMEOUT_ALERT_7D} 筆、有待處理標註回報、合作店家標註完整度 < {COMPLETENESS_ALERT}%、"
                     "座標需核對。只顯示店家層級的匯總數字，不顯示個別顧客資料。", className="tx"),
        ], className="pn"),
    ], acc, tools)


def _kpis(s):
    def link_kpi(label, value, href, sub=None):
        return mui.kpi(label, value, sub, dcc.Link("前往處理", href=href, className="b sm") if href else None)
    return [
        mui.kpi("合作店家", str(s["partners"]),
                f"接單中 {s['active']}・暫停接單 {s['paused']}・平台暫停 {s['suspended']}"),
        mui.kpi("今日訂單", str(s["today_orders"])),
        mui.kpi("今日營業額", ui.price(s["today_revenue"]), "不含已退款"),
        mui.kpi("等待店家接單", str(s["waiting"]), "超過 5 分鐘會自動退款"),
        mui.kpi("今日逾時自動退款", str(s["today_timeouts"])),
        mui.kpi("今日未取餐", str(s["today_no_show"])),
        link_kpi("待審核申請", str(s["pending_apps"]), "/admin/review" if s["pending_apps"] else None),
        link_kpi("待處理標註回報", str(s["open_reports"]), "/admin/reports" if s["open_reports"] else None),
    ]


def _fmt(key, v, r):
    if key == "month_revenue":
        return ui.price(v)
    if key == "reject_rate":
        return "—（樣本少）" if v is None else f"{round(v * 100)}%"
    if key == "rating":
        if v is None:
            return f"尚無（資料源 {ui.rating_text(r['source_rating'])[2:]}）" if ui.is_num(r["source_rating"]) else "尚無"
        return f"★ {v}（{r['reviews']} 則）"
    if key in ("completeness", "nutrition_pct"):
        return "—" if v is None else f"{v}%"
    if key == "name":
        return html.B(v)
    if key == "status":
        cls = {"接單中": "gs", "今日暫停接單": "g", "平台暫停合作": "overdue"}.get(v, "ref")
        return ui.tag(v, cls)
    if key == "coord":
        return v if v == "正常" else html.Span(v, className="warn")
    if key == "open_reports":
        return html.Span(str(v), className="warn") if v else "0"
    return str(v)


@callback(Output("po-kpi", "children"), Output("po-trend", "children"), Output("po-attention", "children"),
          Output("po-table", "children"),
          Input("po-poll", "n_intervals"), Input("po-type", "value"), Input("po-status", "value"),
          Input("po-q", "value"))
def render(_n, typ, status, q):
    aui.require_admin()
    rows = PLATFORM.store_rows()
    s = PLATFORM.summary(rows)
    att = PLATFORM.attention(rows)
    att_ids = {a["store_id"] for a in att}
    # 只有座標問題的店家用較淡的標示，避免蓋過影響食安與下單的問題
    urgent_ids = {a["store_id"] for a in att if not all(t.startswith("座標") for t in a["reasons"])}
    type_order = {t: i for i, t in enumerate(TYPES[1:])}
    rows = sorted(rows, key=lambda r: (type_order.get(r["type"], 9), r["store_id"]))
    att_view = [html.Div([
        html.Div([html.B(a["name"]), html.Span(a["type"], className="tx")]),
        html.Div([ui.tag(t, "g") for t in a["reasons"]], className="tags"),
        html.Button("詳情", id={"type": "po-open", "store": a["store_id"]}, className="b sm", n_clicks=0),
    ], className="att-row") for a in att[:8]] or [html.Div("目前沒有需要處理的店家。", className="tx")]
    if len(att) > 8:
        att_view.append(html.Div(f"另有 {len(att) - 8} 家，可在下方總表選「需要處理」查看。", className="tx"))
    shown = [r for r in rows if (typ in (None, "全部") or r["type"] == typ)
             and (status in (None, "全部") or (r["store_id"] in att_ids if status == "需要處理" else r["status"] == status))
             and (not q or q.strip() in r["name"])]
    if not shown:
        table = html.Div("沒有符合的店家。", className="tx empty-row")
    else:
        head = html.Tr([html.Th(label) for _, label in COLUMNS] + [html.Th("")])
        body = [html.Tr([html.Td(_fmt(k, r[k], r)) for k, _ in COLUMNS] +
                        [html.Td(html.Button("詳情", id={"type": "po-open", "store": r["store_id"]},
                                             className="b sm", n_clicks=0))],
                        className="overdue-row" if r["store_id"] in urgent_ids else
                        ("note-row" if r["store_id"] in att_ids else "")) for r in shown]
        table = html.Table([html.Thead(head), html.Tbody(body)], className="t compact")
    return _kpis(s), mui.bars(s["trend"]), att_view, table


@callback(Output("po-selected", "data"), Input({"type": "po-open", "store": ALL}, "n_clicks"),
          prevent_initial_call=True)
def select(_):
    aui.require_admin()
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    return ctx.triggered_id["store"]


@callback(Output("po-detail", "children"), Input("po-selected", "data"), Input("po-poll", "n_intervals"))
def detail(store_id, _n):
    aui.require_admin()
    if not store_id:
        return None
    d = PLATFORM.store_detail(store_id)
    if d is None:
        return None
    s = d["store"]
    info = contact_info(s)
    row = next(r for r in PLATFORM.store_rows() if r["store_id"] == store_id)

    def kv(k, v):
        return html.Div([html.Span(k, className="tx kv-k"), html.Span(v)], className="r kv")
    dist = [html.Div([html.Span(k), html.B(str(v))], className="r") for k, v in d["status_dist"].items()] or \
        [html.Div("近 30 天沒有訂單。", className="tx")]
    reports = [html.Div([html.Span(f"{r['created_at'][:10]}　{r['dish_id']}・"
                                   f"{'交叉接觸' if r['allergen'] == 'cross_contact' else cat.ALLERGEN_LABEL.get(r['allergen'], r['allergen'])}"
                                   f"（標註：{r['labeled_state']}）"),
                         html.Span(r["resolution"] or r["status"], className="tx")], className="r")
               for r in d["reports"]] or [html.Div("沒有標註回報。", className="tx")]
    logs = [html.Div([html.Span(f"{l['at'][:16].replace('T', ' ')}　{l['action']}"), html.Span(l["detail"], className="tx")],
                     className="r") for l in d["logs"]] or [html.Div("沒有操作紀錄。", className="tx")]
    return html.Div([
        html.Div([html.B(f"{s['name']}（{store_id}）", style={"fontSize": "16px"}),
                  html.Div([ui.tag(row["status"], "gs" if row["status"] == "接單中" else "g"),
                            ui.tag("示範資料", "demo") if s["is_demo"] else ui.tag("真實資料", "ref")], className="tags"),
                  html.Button("關閉", id={"type": "po-open", "store": ""}, className="b sm", n_clicks=0)],
                 className="r"),
        html.Div([
            html.Div([html.B("店家資料"), kv("類型", row["type"]), kv("地址", s.get("address") or "—"),
                      kv("營業時間", info["hours"]), kv("電話", (info["phone"] + info["phone_note"]) or "未提供"),
                      kv("座標", f"{row['coord']}"), kv("資料來源", s.get("source_note") or "—"),
                      kv("入駐申請", d["app"] or ("示範資料" if s["is_demo"] else "—"))], className="stack"),
            html.Div([html.B("近 30 天訂單狀態"), *dist,
                      html.B("餐點與標註"),
                      kv("餐點數", str(row["dish_count"])),
                      kv("過敏原標註完整度", "—" if row["completeness"] is None else f"{row['completeness']}%"),
                      kv("營養標示", "—" if row["nutrition_pct"] is None else f"{row['nutrition_pct']}%"),
                      dcc.Link("到合作店家管理（暫停／恢復）", href="/admin/partners", className="b sm")
                      if s["is_partner"] else None], className="stack"),
            html.Div([html.B("標註回報"), *reports, html.B("操作紀錄"), *logs], className="stack"),
        ], className="g3"),
    ], className="pn detail-pn")


@callback(Output("po-dl", "data"), Input("po-export", "n_clicks"), prevent_initial_call=True)
def export(n):
    aui.require_admin()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["店家代號"] + [label for _, label in COLUMNS] + ["評價則數", "近 7 日逾時", "餐點數"])
    for r in PLATFORM.store_rows():
        w.writerow([r["store_id"]] + ["" if r[k] is None else r[k] for k, _ in COLUMNS] +
                   [r["reviews"], r["timeouts_7d"], r["dish_count"]])
    return dcc.send_string("﻿" + buf.getvalue(), "platform_stores.csv")
