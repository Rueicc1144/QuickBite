"""平台管理後台登入。"""
import dash
import flask
from dash import Input, Output, State, callback, dcc, html, no_update

from components.state import ADMIN, ADMIN_AUTH
from services.orders import OrderError

dash.register_page(__name__, path="/admin/login", title="快行食客｜平台管理登入")

layout = html.Div([
    dcc.Location(id="al-go", refresh=True),
    html.Div([
        html.Div("快行食客 平台管理後台", className="brand"),
        html.Label("Email", htmlFor="al-email", className="tx"),
        dcc.Input(id="al-email", type="email", className="f input", autoComplete="username"),
        html.Label("密碼", htmlFor="al-pw", className="tx"),
        dcc.Input(id="al-pw", type="password", className="f input", autoComplete="current-password", n_submit=0),
        html.Div(id="al-error"),
        html.Button("登入", id="al-login", className="b a", n_clicks=0),
        html.Div("示範帳號見 data/demo_admins.csv（虛構，僅供本機 demo）。", className="tx muted"),
    ], className="pn login-box narrow-box"),
], className="center-page")


@callback(Output("al-go", "href"), Output("al-error", "children"),
          Input("al-login", "n_clicks"), Input("al-pw", "n_submit"),
          State("al-email", "value"), State("al-pw", "value"), prevent_initial_call=True)
def login(n, n_submit, email, pw):
    if not (n or n_submit):
        return no_update, no_update
    try:
        acc = ADMIN_AUTH.login(email, pw)
    except OrderError as e:
        return no_update, html.Div(e.message, className="alert slim")
    flask.session["admin"] = acc
    with ADMIN._conn() as c:
        ADMIN.log(c, f"{acc['manager_name']}（{acc['email']}）", "登入管理後台", "-")
    return "/admin", None
