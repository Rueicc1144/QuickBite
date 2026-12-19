"""M3 店家端：訂單管理（接單、拒單、製作、可取餐、核銷取餐碼）。

店家只看得到、也只能操作自己店的訂單：店家代號取自登入 Session，服務層再以 store_id 檢查。
"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import merchant_ui as mui
from components import ui
from components.state import ORDERS, PICKUP_KEY
from services.pickup import is_token
from datetime import datetime, timedelta

from services.orders import ACCEPT_TIMEOUT_MIN, REJECT_REASONS, OrderError

dash.register_page(__name__, path="/merchant/orders", title="快行食客｜訂單管理")

TABS = [("new", "新訂單", ["placed"]), ("doing", "處理中", ["accepted", "preparing"]),
        ("ready", "待取餐", ["ready"]), ("done", "已完成", ["completed", "refunded", "cancelled", "rejected", "no_show", "expired"])]
ACTIONS = {"placed": [("accept", "接單", "b a")],
           "accepted": [("preparing", "開始製作", "b a")],
           "preparing": [("ready", "製作完成", "b a")]}


def _status_cell(o):
    tags = [ui.tag(o["status_label"], "g")]
    if o["status"] == "placed":   # updated_at 為進入「已送出」的時間
        deadline = datetime.fromisoformat(o["updated_at"]) + timedelta(minutes=ACCEPT_TIMEOUT_MIN)
        tags.append(html.Div(f"請在 {deadline:%H:%M} 前接單，逾時自動退款", className="tx warn"))
    if o.get("reject_reason"):
        tags.append(html.Div(o["reject_reason"], className="tx"))
    return tags


def layout(**_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    return mui.shell("orders", html.B("訂單管理", className="tb-title"), [
        dcc.Interval(id="mo-poll", interval=5000),
        html.Div([dcc.RadioItems(id="mo-tab", value="new", className="s tabs", inline=True,
                                 labelClassName="seg"),
                  html.Div(style={"flex": 1}),
                  html.Div([dcc.Input(id="mo-code", placeholder="輸入取餐碼或掃描 QR，例如 A01",
                                      className="f input", debounce=False, style={"width": "260px"}),
                            html.Button("核銷", id="mo-redeem", className="b a", n_clicks=0)],
                           className="fl")], className="fl wrap"),
        html.Div(id="mo-msg"),
        html.Div(id="mo-table"),
        html.Div("過敏提醒由顧客設定自動帶入，製作與交餐前請再確認。", className="tx"),
    ], acc)


@callback(Output("mo-tab", "options"), Output("mo-table", "children"),
          Input("mo-poll", "n_intervals"), Input("mo-tab", "value"), Input("mo-msg", "children"))
def render(_n, tab, _msg):
    store_id = mui.require_store()
    all_orders = ORDERS.list_for_store(store_id)
    counts = {key: sum(o["status"] in sts for o in all_orders) for key, _, sts in TABS}
    options = [{"label": f"{label} ({counts[key]})", "value": key} for key, label, _ in TABS]
    statuses = next(sts for key, _, sts in TABS if key == tab)
    rows = [o for o in all_orders if o["status"] in statuses]
    if not rows:
        return options, html.Div("目前沒有訂單。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("單號", "餐點", "取餐碼", "用餐情境／預計到店", "顧客備註", "狀態", "操作")])
    body = []
    for o in rows:
        items = "、".join(f"{i['name']} ×{i['qty']}" for i in o["items"])
        when = o["scenario"]
        if o["scenario"] == "商務內用":
            when += f"・{o['arrival_time']}・{o['party_size']} 位"
        elif o["scenario"] == "送至客戶處":
            when += f"・{o['address']}"
        note = ui.tag(f"⚠ {o['allergy_note']}", "g") if o["allergy_note"] else "—"
        acts = [html.Button(label, id={"type": "mo-act", "action": a, "order": o["order_id"]},
                            className=cls, n_clicks=0) for a, label, cls in ACTIONS.get(o["status"], [])]
        if o["status"] == "placed":   # 拒單要選原因，顧客端會看到
            acts.append(html.Details([
                html.Summary("拒單 ▾", className="b"),
                html.Div([html.Button(r, id={"type": "mo-act", "action": f"reject-{i}", "order": o["order_id"]},
                                      className="b sm", n_clicks=0) for i, r in enumerate(REJECT_REASONS)],
                         className="menu"),
            ], className="reject-menu"))
        if o["status"] == "ready":
            acts = [html.Span("等待顧客出示取餐碼", className="tx")]
        body.append(html.Tr([html.Td(html.B(o["order_id"])), html.Td(items), html.Td(o["pickup_code"] or "—"),
                             html.Td(when), html.Td(note), html.Td(_status_cell(o)),
                             html.Td(html.Div(acts, className="fl"))]))
    return options, html.Table([html.Thead(head), html.Tbody(body)], className="t")


@callback(Output("mo-msg", "children"), Output("mo-code", "value"),
          Input({"type": "mo-act", "action": ALL, "order": ALL}, "n_clicks"),
          Input("mo-redeem", "n_clicks"), Input("mo-code", "n_submit"),
          State("mo-code", "value"), prevent_initial_call=True)
def act(_clicks, _redeem, _submit, code):
    store_id = mui.require_store()
    t = ctx.triggered_id
    if not t or not ctx.triggered[0]["value"]:
        return no_update, no_update
    try:
        if t in ("mo-redeem", "mo-code"):
            # 掃描器會把 QR 內容當文字輸入；也可直接輸入取餐碼
            o = ORDERS.redeem_token(store_id, code, PICKUP_KEY) if is_token(code) else ORDERS.redeem(store_id, code)
            return html.Div(f"✓ 取餐碼 {o['pickup_code']} 核銷完成（訂單 {o['order_id']}）", className="toast"), ""
        if t["action"].startswith("reject-"):
            reason = REJECT_REASONS[int(t["action"].split("-", 1)[1])]
            o = ORDERS.reject(t["order"], store_id=store_id, reason=reason)
            msg = f"訂單 {o['order_id']}：已拒單（{o['reject_reason']}），已自動全額退款"
            return html.Div(msg, className="toast"), no_update
        fn = {"accept": ORDERS.accept, "preparing": ORDERS.mark_preparing,
              "ready": ORDERS.mark_ready}[t["action"]]
        o = fn(t["order"], store_id=store_id)
        return html.Div(f"訂單 {o['order_id']}：{o['status_label']}", className="toast"), no_update
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert"), no_update
