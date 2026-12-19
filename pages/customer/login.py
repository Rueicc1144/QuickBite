"""① 登入／註冊（A01、A02、A04、A05）。MVP：Email＋密碼；手機驗證碼與社群登入為擴充。"""
import dash
import flask
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import CUSTOMERS, merged
from services.customers import merge_prefs   # 註冊時的條款版本與時間記錄在 CustomerService.register
from services.orders import OrderError

dash.register_page(__name__, path="/login", title="快行食客｜登入或註冊")


def _safe_next(nxt) -> str:
    """只允許站內路徑，避免被導到外部網站。"""
    return nxt if isinstance(nxt, str) and nxt.startswith("/") and not nxt.startswith("//") else "/"


def layout(next=None, **_):  # noqa: A002 - 網址參數名稱
    return html.Div([
        dcc.Store(id="lg-next", data=_safe_next(next)),
        dcc.Location(id="lg-go", refresh=True),
        html.Div([html.B("快行食客"), dcc.Link("以訪客逛逛", href="/", className="b")], className="h"),
        html.Div([
            html.Div("Logo", className="i", style={"width": "88px", "height": "88px", "margin": "0 auto"}),
            html.B("登入或註冊", className="title center"),
            html.Div("午休也能放心吃", className="m center"),
            html.Div("下單前需要登入；訪客時設定的過敏原與偏好，登入後會合併到帳號，不會遺失。", className="m center")
            if next else None,
            ui.segmented("lg-mode", ["登入", "註冊"], "登入"),
            html.Div([html.Span("手機（驗證碼登入為擴充功能，示範版請用 Email）", className="m")]),
            html.Label("Email", htmlFor="lg-email", className="m"),
            dcc.Input(id="lg-email", type="email", className="f input", autoComplete="username"),
            html.Div([html.Label("暱稱", htmlFor="lg-name", className="m"),
                      dcc.Input(id="lg-name", className="f input", autoComplete="nickname")],
                     id="lg-name-row", className="stack hidden"),
            html.Label("密碼", htmlFor="lg-pw", className="m"),
            dcc.Input(id="lg-pw", type="password", className="f input", autoComplete="current-password", n_submit=0),
            dcc.Checklist(id="lg-agree", options=[{"label": "我同意服務條款與隱私政策（勾選後才能繼續）", "value": "yes"}],
                          value=[], className="ack"),
            html.Div(id="lg-msg"),
            html.Button("登入／註冊", id="lg-submit", className="b a wide", n_clicks=0),
            html.Div("或使用", className="m center"),
            html.Div([html.Button(n, className="b dis", disabled=True) for n in ("Google", "Apple", "LINE")],
                     className="fl center-row"),
            html.Div("社群登入為擴充功能，示範版未開放。示範帳號見 data/demo_customers.csv。", className="m center"),
        ], className="bd"),
    ])


@callback(Output("lg-name-row", "className"), Output("lg-submit", "children"), Input("lg-mode", "value"))
def _mode(mode):
    return ("stack" if mode == "註冊" else "stack hidden"), ("註冊並登入" if mode == "註冊" else "登入")


@callback(Output("lg-go", "href"), Output("lg-msg", "children"), Output("prefs", "data", allow_duplicate=True),
          Input("lg-submit", "n_clicks"), Input("lg-pw", "n_submit"),
          State("lg-mode", "value"), State("lg-email", "value"), State("lg-name", "value"), State("lg-pw", "value"),
          State("lg-agree", "value"), State("lg-next", "data"), State("prefs", "data"), prevent_initial_call=True)
def submit(n, n_submit, mode, email, name, pw, agree, nxt, prefs):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update, no_update, no_update
    if not agree:
        return no_update, html.Div("請先勾選同意服務條款與隱私政策", className="alert"), no_update
    try:
        user = CUSTOMERS.register(email, name, pw, True) if mode == "註冊" else CUSTOMERS.login(email, pw)
    except OrderError as e:
        return no_update, html.Div(e.message, className="alert"), no_update
    flask.session["customer"] = user
    combined = merge_prefs(merged(prefs), CUSTOMERS.get_prefs(user["user_id"]))
    CUSTOMERS.save_prefs(user["user_id"], combined)
    return _safe_next(nxt), None, combined
