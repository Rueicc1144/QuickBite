"""M9 申請狀態查詢。以申請編號加 Email 查詢，兩者都要對。"""
import dash
import flask
from dash import Input, Output, State, callback, dcc, html, no_update

from components.state import ADMIN, MERCHANT
from services.merchant import APP_STEPS

dash.register_page(__name__, path="/merchant/applied", title="快行食客｜申請進度")


def _status(app):
    status, step = app["status"], app["step"]
    rows = []
    for i, label in enumerate(APP_STEPS):
        if status == "rejected":
            state = "—"
        else:
            state = "✓ 完成" if i < step or status == "approved" else ("進行中" if i == step else "等待中")
        rows.append(html.Div([html.Span(label), html.Span(state, className="ok" if state.startswith("✓") else "tx")],
                             className="r"))
    title = {"reviewing": "申請已送出，審核中", "need_docs": "需要補件", "approved": "審核通過！",
             "rejected": "申請未通過"}[status]
    out = [html.Img(src="/assets/applied_hero.svg", alt="", className="hero-icon"), html.B(title, style={"fontSize": "20px"}),
           html.Div(f"申請編號 {app['app_id']}。審核結果會顯示在這裡。", className="tx"),
           html.Div([html.B("審核進度"), *rows], className="pn")]
    if status == "approved":
        t = ADMIN.activation_for(app["app_id"])
        if t and not t["used"]:
            out.append(html.Div([html.B("開通後台帳號"),
                                 html.Div("用下面的連結設定密碼，就能登入店家後台（連結只能使用一次）。", className="tx"),
                                 dcc.Link("前往開通", href=f"/merchant/activate/{t['token']}", className="b a")],
                                className="pn"))
        else:
            out.append(html.Div([html.B("帳號已開通"), dcc.Link("登入店家後台", href="/merchant/login", className="b a")],
                                className="pn"))
    elif status == "rejected":
        out.append(html.Div([html.B("退回原因"), html.Div(app["note"] or "—", className="tx")], className="pn warn-pn"))
    else:
        note = app["note"] if status == "need_docs" else \
            "目前不需要補件。需要補件時會在這裡顯示，例：營業登記證明影像不清楚，請重新上傳。"
        out.append(html.Div([html.B("補件"), html.Div(note, className="tx"),
                             html.Button("補上傳文件", className="b dis", disabled=True, title="尚未開放")],
                            className="pn warn-pn" if status == "need_docs" else "pn"))
        out.append(html.Div([html.Button("修改申請資料", className="b dis", disabled=True, title="尚未開放")], className="fl"))
    return out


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
