"""審核通過後的開通頁：店家設定密碼，建立後台帳號。連結只能使用一次。"""
import dash
from dash import Input, Output, State, callback, dcc, html, no_update

from components.state import ADMIN
from services.auth import MIN_PASSWORD
from services.orders import OrderError

dash.register_page(__name__, path_template="/merchant/activate/<token>", title="快行食客｜開通店家帳號")


def layout(token=None, **_):
    return html.Div([
        dcc.Store(id="ac-token", data=token),
        html.Div([
            html.Div("開通店家後台帳號", className="brand"),
            html.Div(f"設定登入密碼（至少 {MIN_PASSWORD} 碼）。帳號為申請時填寫的 Email。", className="tx"),
            html.Label("密碼", htmlFor="ac-pw", className="tx"),
            dcc.Input(id="ac-pw", type="password", className="f input", autoComplete="new-password"),
            html.Label("再輸入一次", htmlFor="ac-pw2", className="tx"),
            dcc.Input(id="ac-pw2", type="password", className="f input", autoComplete="new-password"),
            html.Div(id="ac-msg"),
            html.Button("開通帳號", id="ac-go", className="b a", n_clicks=0),
        ], className="pn login-box narrow-box"),
    ], className="center-page")


@callback(Output("ac-msg", "children"), Input("ac-go", "n_clicks"),
          State("ac-token", "data"), State("ac-pw", "value"), State("ac-pw2", "value"), prevent_initial_call=True)
def activate(n, token, pw, pw2):
    if not n:
        return no_update
    if (pw or "") != (pw2 or ""):
        return html.Div("兩次輸入的密碼不一樣", className="alert slim")
    try:
        r = ADMIN.activate(token, pw)
    except OrderError as e:
        return html.Div(e.message, className="alert slim")
    return html.Div([html.Div(f"✓ 已開通，帳號 {r['email']}。", className="toast slim"),
                     dcc.Link("前往登入", href="/merchant/login", className="b a")], className="stack")
