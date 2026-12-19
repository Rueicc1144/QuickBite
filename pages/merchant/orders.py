"""M3 店家端：訂單管理（接單、拒單、製作、可取餐、核銷取餐碼）。

MVP 尚未做店家登入，以下拉選單切換示範合作店家；服務層仍以 store_id 檢查訂單歸屬。
"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import ORDERS
from services import catalog as cat
from services.orders import OrderError

dash.register_page(__name__, path="/merchant", title="快行食客｜店家後台")

TABS = [("new", "新訂單", ["placed"]), ("doing", "處理中", ["accepted", "preparing"]),
        ("ready", "待取餐", ["ready"]), ("done", "已完成", ["completed", "refunded", "cancelled", "rejected"])]
ACTIONS = {"placed": [("accept", "接單", "b a"), ("reject", "拒單", "b")],
           "accepted": [("preparing", "開始製作", "b a")],
           "preparing": [("ready", "製作完成", "b a")]}


def _partner_stores():
    return [s for s in cat.list_stores() if s["is_partner"]]


def layout(**_):
    stores = _partner_stores()
    return html.Div([
        dcc.Interval(id="mo-poll", interval=5000),
        html.Div([
            html.Div([html.Div("快行食客", className="lg-t"), html.Span("店家後台", className="lg-s")], className="lg"),
            html.A("訂單管理", className="on"),
            html.Div(style={"flex": 1}),
            dcc.Link("回顧客端", href="/", className="sb-link"),
        ], className="sb"),
        html.Div([
            html.Div([
                html.B("訂單管理", style={"fontSize": "18px"}),
                html.Div([html.Span("示範店家", className="tx"),
                          dcc.Dropdown(id="mo-store", options=[{"label": s["name"], "value": s["store_id"]}
                                                               for s in stores],
                                       value=stores[0]["store_id"], clearable=False, className="store-dd")],
                         className="fl"),
            ], className="tb"),
            html.Div([
                html.Div([dcc.RadioItems(id="mo-tab", value="new", className="s tabs", inline=True,
                                         labelClassName="seg"),
                          html.Div(style={"flex": 1}),
                          html.Div([dcc.Input(id="mo-code", placeholder="輸入取餐碼核銷，例如 A01",
                                              className="f input", debounce=False,
                                              style={"width": "260px"}),
                                    html.Button("核銷", id="mo-redeem", className="b a", n_clicks=0)],
                                   className="fl")], className="fl wrap"),
                html.Div(id="mo-msg"),
                html.Div(id="mo-table"),
                html.Div("過敏提醒由顧客設定自動帶入，製作與交餐前請再確認。", className="tx"),
            ], className="ct"),
        ], className="mn"),
    ], className="w")


@callback(Output("mo-tab", "options"), Output("mo-table", "children"),
          Input("mo-poll", "n_intervals"), Input("mo-store", "value"), Input("mo-tab", "value"),
          Input("mo-msg", "children"))
def render(_n, store_id, tab, _msg):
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
        if o["status"] == "ready":
            acts = [html.Span("等待顧客出示取餐碼", className="tx")]
        body.append(html.Tr([html.Td(html.B(o["order_id"])), html.Td(items), html.Td(o["pickup_code"] or "—"),
                             html.Td(when), html.Td(note), html.Td(ui.tag(o["status_label"], "g")),
                             html.Td(html.Div(acts, className="fl"))]))
    return options, html.Table([html.Thead(head), html.Tbody(body)], className="t")


@callback(Output("mo-msg", "children"), Output("mo-code", "value"),
          Input({"type": "mo-act", "action": ALL, "order": ALL}, "n_clicks"),
          Input("mo-redeem", "n_clicks"), Input("mo-code", "n_submit"),
          State("mo-store", "value"), State("mo-code", "value"), prevent_initial_call=True)
def act(_clicks, _redeem, _submit, store_id, code):
    t = ctx.triggered_id
    if not t or not ctx.triggered[0]["value"]:
        return no_update, no_update
    try:
        if t in ("mo-redeem", "mo-code"):
            o = ORDERS.redeem(store_id, code)
            return html.Div(f"✓ 取餐碼 {o['pickup_code']} 核銷完成（訂單 {o['order_id']}）", className="toast"), ""
        fn = {"accept": ORDERS.accept, "reject": ORDERS.reject, "preparing": ORDERS.mark_preparing,
              "ready": ORDERS.mark_ready}[t["action"]]
        o = fn(t["order"], store_id=store_id)
        return html.Div(f"訂單 {o['order_id']}：{o['status_label']}", className="toast"), no_update
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert"), no_update
