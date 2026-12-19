"""M6 統計分析。只顯示匯總數字，不顯示個別顧客；樣本太少時不顯示細項。"""
import csv
import io

import dash
from dash import Input, Output, State, callback, dcc, html

from components import merchant_ui as mui
from components import ui
from components.state import MERCHANT, ORDERS
from services import catalog as cat
from services.merchant import MIN_SAMPLE
from services.orders import SCENARIOS

dash.register_page(__name__, path="/merchant/stats", title="快行食客｜統計分析")


def layout(**_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    tools = html.Div([
        ui.segmented("ms-range", [{"label": "近 30 日", "value": 30}, {"label": "近 7 日", "value": 7}], 30),
        html.Button("匯出 CSV", id="ms-export", className="b", n_clicks=0),
        dcc.Download(id="ms-download"),
    ], className="fl")
    return mui.shell("stats", html.B("統計分析", className="tb-title"), [
        html.Div(id="ms-kpi", className="kp"),
        html.Div([
            html.Div([html.B("訂單時段分布"), html.Div(id="ms-slots")], className="pn"),
            html.Div([html.B("用餐方式占比"), html.Div(id="ms-scen")], className="pn"),
        ], className="g2"),
        html.Div([
            html.Div([html.B("餐點銷售排行"), html.Div(id="ms-rank")], className="pn"),
            html.Div([html.B("客人需求洞察"),
                      html.Div("需要記錄顧客的瀏覽與篩選行為才能計算（例如「設定甲殼類過敏的客人看過你的店」），"
                               "目前尚未收集這類資料，因此不顯示數字。", className="tx"),
                      dcc.Link("補齊標註，增加曝光", href="/merchant/menu?tab=todo", className="b")],
                     className="pn"),
        ], className="g11"),
        html.Div(f"統計皆為匯總數字，不顯示個別顧客的姓名或聯絡方式；樣本少於 {MIN_SAMPLE} 筆時不顯示細項，避免辨識個人。",
                 className="tx"),
    ], acc, tools)


def _small():
    return html.Div(f"樣本少於 {MIN_SAMPLE} 筆，暫不顯示細項。", className="tx")


@callback(Output("ms-kpi", "children"), Output("ms-slots", "children"), Output("ms-scen", "children"),
          Output("ms-rank", "children"), Input("ms-range", "value"))
def render(days):
    store_id = mui.require_store()
    store = cat.get_store(store_id)
    s = MERCHANT.stats(ORDERS.list_for_store(store_id), days=days)
    rating = ui.rating_text(store["rating"])
    kpis = [mui.kpi("訂單數", str(s["orders"])), mui.kpi("營業額", ui.price(s["revenue"])),
            mui.kpi("回購率", f"{s['repeat_rate']}%" if s["repeat_rate"] is not None else "—",
                    "30 日內再訂的顧客比例"),
            mui.kpi("店家評價", rating, None if store["is_demo"] else store["rating_source"])]
    slots = mui.bars(list(s["slots"].items())) if s["slots"] else _small()
    scen = [html.Div([html.Span(k), html.B(f"{s['scenarios'].get(k, 0)}%")], className="r")
            for k in SCENARIOS] if s["scenarios"] else _small()
    rank = [html.Div([html.Span(f"{i}. {name}"), html.B(f"{n} 份")], className="r")
            for i, (name, n) in enumerate(s["top_dishes"], 1)] or [html.Div("這段期間還沒有訂單。", className="tx")]
    return kpis, slots, scen, rank


@callback(Output("ms-download", "data"), Input("ms-export", "n_clicks"), State("ms-range", "value"),
          prevent_initial_call=True)
def export(n, days):
    store_id = mui.require_store()
    s = MERCHANT.stats(ORDERS.list_for_store(store_id), days=days)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["日期", "訂單數"])
    w.writerows(s["daily"])
    w.writerow([])
    w.writerow(["餐點", "份數"])
    w.writerows(s["top_dishes"])
    # 加 BOM 讓 Excel 正確顯示中文；只有匯總數字，沒有顧客資料
    return dcc.send_string("﻿" + buf.getvalue(), f"{store_id}_stats_{days}d.csv")
