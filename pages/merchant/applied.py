"""M9 申請狀態查詢。以申請編號加 Email 查詢，兩者都要對。"""
import dash
import flask
from dash import Input, Output, State, callback, dcc, html, no_update

from components.state import MERCHANT
from services.merchant import APP_STEPS

dash.register_page(__name__, path="/merchant/applied", title="快行食客｜申請進度")


def _status(app):
    step = app["step"]
    rows = []
    for i, label in enumerate(APP_STEPS):
        state = "✓ 完成" if i < step else ("進行中" if i == step else "等待中")
        rows.append(html.Div([html.Span(label), html.Span(state, className="ok" if i < step else "tx")], className="r"))
    note = app["note"] or "目前不需要補件。需要補件時會在這裡顯示，例：營業登記證明影像不清楚，請重新上傳。"
    return [
        html.Div("送出圖示", className="i hero-sm"),
        html.B("申請已送出，審核中", style={"fontSize": "20px"}),
        html.Div(f"申請編號 {app['app_id']}。預計 5 個工作天內以 Email 通知結果（示範版不會寄信）。", className="tx"),
        html.Div([html.B("審核進度"), *rows], className="pn"),
        html.Div([html.B("補件"), html.Div(note, className="tx"),
                  html.Button("補上傳文件（示範版未開放）", className="b dis", disabled=True)], className="pn"),
        html.Div([html.Button("修改申請資料（示範版未開放）", className="b dis", disabled=True)], className="fl"),
    ]


def layout(**_):
    last = flask.session.get("last_application")
    app = MERCHANT.get_application(last["app_id"], last["email"]) if last else None
    return html.Div([
        html.Div([html.B("快行食客 店家申請入駐", style={"fontSize": "18px"}),
                  dcc.Link("登入", href="/merchant/login", className="b")], className="tb"),
        html.Div([
            html.Div(_status(app) if app else [], id="apd-result", className="stack"),
            html.Div([
                html.B("查詢申請進度"),
                html.Div("輸入申請編號與 Email 可隨時查詢進度", className="tx"),
                html.Div([dcc.Input(id="apd-id", placeholder="申請編號，例如 AP-0001", className="f input"),
                          dcc.Input(id="apd-email", placeholder="申請時填寫的 Email", type="email", className="f input"),
                          html.Button("查詢", id="apd-search", className="b a", n_clicks=0)], className="fl wrap"),
                html.Div(id="apd-msg"),
            ], className="pn"),
        ], className="ct narrow-ct"),
    ], className="apply-page")


@callback(Output("apd-result", "children"), Output("apd-msg", "children"),
          Input("apd-search", "n_clicks"), State("apd-id", "value"), State("apd-email", "value"),
          prevent_initial_call=True)
def search(n, app_id, email):
    if not n:
        return no_update, no_update
    app = MERCHANT.get_application(app_id, email)
    if app is None:
        return no_update, html.Div("查無此申請，請確認申請編號與 Email。", className="alert slim")
    return _status(app), None
