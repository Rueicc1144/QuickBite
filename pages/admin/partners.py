"""A3 合作店家管理：標註完整度、暫停與恢復合作、匯出名單。"""
import csv
import io

import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import admin_ui as aui
from components import ui
from components.state import ADMIN, ORDERS
from services.admin import SUSPEND_REASONS
from services.orders import OrderError

dash.register_page(__name__, path="/admin/partners", title="快行食客｜合作店家")

TABS = [("all", "全部"), ("active", "合作中"), ("suspended", "已暫停"), ("todo", "標註未完成")]


def layout(**_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    tools = html.Div([html.Button("匯出名單", id="ap-export", className="b", n_clicks=0), dcc.Download(id="ap-dl")])
    return aui.shell("partners", html.B("合作店家", className="tb-title"), [
        dcc.Store(id="ap-selected"),
        html.Div([dcc.Input(id="ap-q", placeholder="搜尋店名", className="f input", debounce=True,
                            style={"width": "240px"}),
                  dcc.RadioItems(id="ap-tab", value="all", className="s tabs", inline=True, labelClassName="seg")],
                 className="fl wrap"),
        html.Div(id="ap-msg"),
        html.Div(id="ap-table"),
        html.Div(id="ap-panel"),
    ], acc, tools)


def _rows():
    return ADMIN.partners(ORDERS.list_for_store)


@callback(Output("ap-tab", "options"), Output("ap-table", "children"),
          Input("ap-tab", "value"), Input("ap-q", "value"), Input("ap-msg", "children"))
def render(tab, q, _msg):
    aui.require_admin()
    rows = _rows()
    groups = {"all": rows, "active": [r for r in rows if not r["suspended"]],
              "suspended": [r for r in rows if r["suspended"]],
              "todo": [r for r in rows if r["completeness"] is not None and r["completeness"] < 100]}
    options = [{"label": f"{label} {len(groups[k])}", "value": k} for k, label in TABS]
    shown = [r for r in groups[tab] if not q or q.strip() in r["name"]]
    if not shown:
        return options, html.Div("沒有符合的店家。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("店名", "狀態", "過敏原標註完整度", "餐點數", "本月訂單", "")])
    body = []
    for r in shown:
        comp = r["completeness"]
        comp_view = "—（尚無餐點）" if comp is None else \
            html.Span(f"✓ {comp}% 已標註", className="ok") if comp == 100 else html.Span(f"？ {comp}% 已標註", className="warn")
        body.append(html.Tr([
            html.Td(html.B(r["name"])),
            html.Td(ui.tag("已暫停", "g") if r["suspended"] else ui.tag("合作中", "gs")),
            html.Td(comp_view), html.Td(str(r["dish_count"])), html.Td(str(r["month_orders"])),
            html.Td(html.Button("管理", id={"type": "ap-manage", "store": r["store_id"]}, className="b sm", n_clicks=0)),
        ]))
    return options, html.Table([html.Thead(head), html.Tbody(body)], className="t")


@callback(Output("ap-selected", "data"), Input({"type": "ap-manage", "store": ALL}, "n_clicks"),
          prevent_initial_call=True)
def select(_):
    aui.require_admin()
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    return ctx.triggered_id["store"]


@callback(Output("ap-panel", "children"), Input("ap-selected", "data"), Input("ap-msg", "children"))
def panel(store_id, _msg):
    aui.require_admin()
    if not store_id:
        return html.Div("選取店家後，可在這裡暫停或恢復合作。", className="tx")
    r = next((x for x in _rows() if x["store_id"] == store_id), None)
    if r is None:
        return None
    if r["suspended"]:
        st = r["status"] or {}
        return html.Div([
            html.B(f"{r['name']}：已暫停合作"),
            html.Div(f"原因：{st.get('reason', '—')}　備註：{st.get('note') or '—'}　時間：{(st.get('updated_at') or '')[:16].replace('T', ' ')}",
                     className="tx"),
            html.Button("恢復合作", id="ap-resume", className="b a", n_clicks=0),
            html.Button("確認暫停", id="ap-suspend", className="hidden", n_clicks=0),
            dcc.Dropdown(id="ap-reason", options=SUSPEND_REASONS, className="hidden"),
            dcc.Input(id="ap-note", className="hidden"),
        ], className="pn")
    return html.Div([
        html.B(f"暫停合作：{r['name']}"),
        html.Div([html.Div([html.Span("原因", className="tx"),
                            dcc.Dropdown(id="ap-reason", options=SUSPEND_REASONS, placeholder="請選擇",
                                         className="reason-dd")], className="fld"),
                  html.Div([html.Label("備註", htmlFor="ap-note", className="tx"),
                            dcc.Input(id="ap-note", className="f input")], className="fld grow")], className="fl"),
        html.Div([html.Button("確認暫停", id="ap-suspend", className="b a", n_clicks=0),
                  html.Button("恢復合作", id="ap-resume", className="hidden", n_clicks=0)], className="fl"),
        html.Div(f"暫停後顧客端不再顯示該店；進行中的訂單需先處理完（目前 {r['active_orders']} 筆）。所有操作寫入操作紀錄。",
                 className="tx"),
    ], className="pn")


@callback(Output("ap-msg", "children"),
          Input("ap-suspend", "n_clicks"), Input("ap-resume", "n_clicks"),
          State("ap-selected", "data"), State("ap-reason", "value"), State("ap-note", "value"),
          prevent_initial_call=True)
def act(_s, _r, store_id, reason, note):
    acc = aui.require_admin()
    if not ctx.triggered or not ctx.triggered[0]["value"] or not store_id:
        return no_update
    r = next(x for x in _rows() if x["store_id"] == store_id)
    try:
        if ctx.triggered_id == "ap-suspend":
            ADMIN.suspend(store_id, aui.actor(acc), reason, note, r["active_orders"])
            return html.Div(f"已暫停 {r['name']} 的合作，顧客端不再顯示。", className="toast slim")
        ADMIN.resume(store_id, aui.actor(acc))
        return html.Div(f"已恢復 {r['name']} 的合作。", className="toast slim")
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert slim")


@callback(Output("ap-dl", "data"), Input("ap-export", "n_clicks"), prevent_initial_call=True)
def export(n):
    aui.require_admin()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["店家代號", "店名", "狀態", "過敏原標註完整度(%)", "餐點數", "本月訂單"])
    for r in _rows():
        w.writerow([r["store_id"], r["name"], "已暫停" if r["suspended"] else "合作中",
                    "" if r["completeness"] is None else r["completeness"], r["dish_count"], r["month_orders"]])
    return dcc.send_string("﻿" + buf.getvalue(), "partners.csv")
