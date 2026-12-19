"""M1 店家登入／申請入駐。"""
import dash
import flask
from dash import Input, Output, State, callback, dcc, html, no_update

from components.state import AUTH
from services.orders import OrderError

dash.register_page(__name__, path="/merchant/login", title="快行食客｜店家登入")

layout = html.Div([
    dcc.Location(id="ml-go", refresh=True),
    html.Div([
        html.Div([
            html.Div("快行食客 店家後台", className="brand"),
            html.Div("讓外勤上班族直接找到你的健康餐。自己管理餐點與過敏原標註，查看客人點餐統計。", className="tx"),
            html.Img(src="/assets/merchant_hero.svg", alt="店家用平板接單，顧客到店出示取餐碼領取",
                     className="hero-img"),
        ], className="login-intro"),
        html.Div([
            html.Div([html.Span("店家登入", className="seg-on"),
                      dcc.Link("申請入駐", href="/merchant/apply", className="seg-off")], className="s two"),
            html.Label("Email", htmlFor="ml-email", className="tx"),
            dcc.Input(id="ml-email", type="email", placeholder="store@example.com", className="f input",
                      autoComplete="username"),
            html.Label("密碼", htmlFor="ml-pw", className="tx"),
            dcc.Input(id="ml-pw", type="password", className="f input", autoComplete="current-password",
                      n_submit=0),
            html.Div(id="ml-error"),
            html.Button("登入後台", id="ml-login", className="b a", n_clicks=0),
            html.Span("忘記密碼？請聯絡平台管理員", className="tx"),
            html.Div("還不是合作店家？選「申請入駐」填寫店家資料，審核通過後開通。", className="tx"),
            dcc.Link("查詢申請進度 ›", href="/merchant/applied", className="tx link"),
            html.Div("測試帳號見 data/demo_accounts.csv", className="tx muted demo-only"),
        ], className="pn login-box"),
    ], className="login-wrap"),
], className="center-page")


@callback(Output("ml-go", "href"), Output("ml-error", "children"),
          Input("ml-login", "n_clicks"), Input("ml-pw", "n_submit"),
          State("ml-email", "value"), State("ml-pw", "value"), prevent_initial_call=True)
def login(n, n_submit, email, pw):
    if not (n or n_submit):
        return no_update, no_update
    try:
        acc = AUTH.login(email, pw)
    except OrderError as e:
        return no_update, html.Div(e.message, className="alert slim")
    flask.session["merchant"] = acc
    return "/merchant", None
