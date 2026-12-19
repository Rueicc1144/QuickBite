"""⑫ 訂單列表（F05）。"""
import dash
from dash import Input, Output, callback, dcc, html

from components import ui
from components.state import ORDERS, current_user_id
from services import catalog as cat
from services.orders import ACTIVE

dash.register_page(__name__, path="/orders", title="快行食客｜訂單")

layout = html.Div([
    dcc.Interval(id="ol-poll", interval=5000),
    html.Div([html.B("訂單"), html.Span()], className="h"),
    html.Div(id="ol-body", className="bd"),
])


def _card(o):
    store = cat.get_store(o["store_id"])
    items = "、".join(f"{i['name']} ×{i['qty']}" for i in o["items"])
    active = o["status"] in ACTIVE
    return html.Div([
        html.Div([html.B(store["name"]),
                  ui.tag(o["status_label"], "g") if active else html.Span(o["status_label"], className="m")],
                 className="r"),
        html.Div(f"{items}・{ui.price(o['total'])}", className="m"),
        html.Div([html.Span(f"取餐碼 {o['pickup_code']}" if o["pickup_code"] else o["created_at"][5:16].replace("T", " "),
                            className="m"),
                  dcc.Link("繼續付款", href=f"/pay/{o['order_id']}", className="b a")
                  if o["status"] == "pending_payment" else
                  dcc.Link("查看進度" if active else "查看明細", href=f"/order/{o['order_id']}",
                           className="b a" if active else "b")], className="r"),
    ], className="sec accent" if active else "sec")


@callback(Output("ol-body", "children"), Input("ol-poll", "n_intervals"))
def render(_):
    uid = current_user_id()
    if not uid:
        return ui.login_prompt("/orders")
    orders = ORDERS.list_for_user(uid)
    active = [o for o in orders if o["status"] in ACTIVE]
    past = [o for o in orders if o["status"] not in ACTIVE]
    if not orders:
        return [html.Div("還沒有訂單。", className="m"), dcc.Link("去首頁找餐點", href="/", className="b a wide")]
    return [html.B(f"進行中（{len(active)}）"), *[_card(o) for o in active],
            html.B("歷史訂單", style={"marginTop": "8px"}), *[_card(o) for o in past],
            html.Div("沒有更多訂單了", className="m center")]
