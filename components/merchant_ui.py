"""店家後台共用：登入狀態、側欄、上方列（接單中開關、登出）。

權限不能只靠隱藏介面：每個頁面載入與每個回呼都要用 current_account() 檢查。
"""
from __future__ import annotations

import flask
from dash import Input, Output, State, callback, dcc, html, no_update
from dash.exceptions import PreventUpdate

from components import ui
from components.state import MERCHANT
from services import catalog as cat

NAV = [("dash", "/merchant", "總覽"), ("orders", "/merchant/orders", "訂單管理"),
       ("menu", "/merchant/menu", "餐點管理"), ("stats", "/merchant/stats", "統計分析"),
       ("settings", "/merchant/settings", "店家設定")]


def current_account() -> dict | None:
    try:
        return flask.session.get("merchant")
    except RuntimeError:  # 不在請求中（例如單元測試）
        return None


def require_store() -> str:
    """回呼用：沒登入就不更新任何東西。"""
    acc = current_account()
    if not acc:
        raise PreventUpdate
    return acc["store_id"]


def login_required():
    return html.Div([
        html.Div([html.B("請先登入店家後台", style={"fontSize": "18px"}),
                  dcc.Link("前往登入", href="/merchant/login", className="b a")], className="pn narrow"),
    ], className="center-page")


def shell(active: str, title, content, account: dict, tools=None):
    store = cat.get_store(account["store_id"])
    settings = MERCHANT.get_settings(account["store_id"])
    side = [html.Div([html.Div("快行食客", className="lg-t"), html.Span("店家後台", className="lg-s")], className="lg")]
    side += [dcc.Link(label, href=href, className="on" if key == active else "") for key, href, label in NAV]
    side += [html.Div(style={"flex": 1}),
             html.Span("說明與客服（示範版未開放）", className="sb-muted"),
             dcc.Link("回顧客端", href="/")]
    top = html.Div([
        html.Div([title, tools] if tools else [title], className="fl"),
        html.Div([
            html.Div([html.Span("接單中", className="tx"),
                      ui.switch_only("m-accepting", settings["accepting"])], className="fl"),
            html.Span(f"{store['name']}・{account['manager_name']}", className="tx"),
            html.Button("登出", id="m-logout", className="b", n_clicks=0),
        ], className="fl"),
    ], className="tb")
    return html.Div([
        dcc.Location(id="m-nav", refresh=True),
        html.Div(side, className="sb"),
        html.Div([top, html.Div(id="m-accepting-msg"), html.Div(content, className="ct")], className="mn"),
    ], className="w")


def kpi(label, value, sub=None, extra=None):
    return html.Div([html.Span(label, className="tx"), html.B(value),
                     html.Span(sub, className="tx") if sub else None, extra], className="k")


def bars(pairs, color_class=""):
    """簡單長條圖（CSS），數值同時以文字標示，不只靠長條高度。"""
    top = max([v for _, v in pairs] + [1])
    return html.Div([
        html.Div([html.Div(html.Span(str(v), className="bar-v"), className="bar",
                           style={"height": f"{max(4, 140 * v / top)}px"}) for _, v in pairs],
                 className=f"bars {color_class}"),
        html.Div([html.Span(label) for label, _ in pairs], className="lb"),
    ])


def annotation_source(d: dict) -> str:
    if d.get("store_confirmed_on"):
        return f"店家確認・{d['store_confirmed_on']}"
    return f"團隊標註・{d.get('captured_on') or '—'}"


@callback(Output("m-accepting-msg", "children"), Input("m-accepting", "value"), prevent_initial_call=True)
def _toggle_accepting(value):
    store_id = require_store()
    accepting = bool(value)
    MERCHANT.set_accepting(store_id, accepting)
    if accepting:
        return html.Div("已恢復接單，顧客端會顯示「訂這份」。", className="toast slim")
    return html.Div("已暫停接單：顧客端不會推薦你的餐點，並顯示「今日暫停接單」。", className="alert slim")


@callback(Output("m-nav", "href"), Input("m-logout", "n_clicks"), State("m-nav", "pathname"),
          prevent_initial_call=True)
def _logout(n, _path):
    if not n:
        return no_update
    flask.session.pop("merchant", None)
    return "/merchant/login"
