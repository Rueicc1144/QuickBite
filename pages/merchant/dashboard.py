"""M2 店家總覽（今日數字、近 7／30 日訂單、熱銷餐點、補標註提醒）。"""
from datetime import date, timedelta

import dash
from dash import Input, Output, callback, dcc, html

from components import merchant_ui as mui
from components import ui
from components.state import MERCHANT, ORDERS
from services import catalog as cat
from services.merchant import MerchantService

dash.register_page(__name__, path="/merchant", title="快行食客｜店家總覽")


def layout(**_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    return mui.shell("dash", html.B("今日總覽", className="tb-title"), [
        dcc.Interval(id="md-poll", interval=10000),
        html.Div(id="md-kpi", className="kp"),
        html.Div([
            html.Div([html.Div([html.B("近期訂單數"),
                                ui.segmented("md-range", [{"label": "7 日", "value": 7},
                                                          {"label": "30 日", "value": 30}], 7)],
                               className="r"),
                      html.Div(id="md-chart")], className="pn"),
            html.Div([html.B("熱銷餐點 Top 5（本週）"), html.Div(id="md-top")], className="pn"),
        ], className="g2"),
        html.Div(id="md-unknown"),
    ], acc)


def _delta(a, b, pct=False):
    if pct:
        if not b:
            return "較昨日 —"
        return f"較昨日 {round(100 * (a - b) / b):+d}%"
    return f"較昨日 {a - b:+d}"


@callback(Output("md-kpi", "children"), Output("md-chart", "children"), Output("md-top", "children"),
          Output("md-unknown", "children"), Input("md-poll", "n_intervals"), Input("md-range", "value"))
def render(_n, days):
    store_id = mui.require_store()
    orders = ORDERS.list_for_store(store_id)
    today = date.today()
    t_stats = MERCHANT.stats(orders, days=1)
    y_orders = [o for o in orders if o["created_at"][:10] == (today - timedelta(1)).isoformat()]
    y_stats = MERCHANT.stats(y_orders, days=2)   # 只含昨日的訂單，取 2 日區間即涵蓋昨日
    y_count = y_stats["orders"]
    pending = sum(o["status"] == "placed" for o in orders)
    kpis = [
        mui.kpi("今日訂單", str(t_stats["orders"]), _delta(t_stats["orders"], y_count)),
        mui.kpi("今日營業額", ui.price(t_stats["revenue"]), _delta(t_stats["revenue"], y_stats["revenue"], pct=True)),
        mui.kpi("平均客單", ui.price(t_stats["avg"])),
        mui.kpi("待處理訂單", str(pending), extra=dcc.Link("前往處理", href="/merchant/orders", className="b a")),
    ]
    s = MERCHANT.stats(orders, days=days)
    step = 1 if days == 7 else 5
    pairs = [(d[5:], c) for d, c in s["daily"]]
    if step > 1:  # 30 日改為每 5 日一格
        pairs = [(pairs[i][0], sum(c for _, c in pairs[i:i + step])) for i in range(0, len(pairs), step)]
    chart = [mui.bars(pairs), html.Div("依實際訂單計算（不含待付款）。", className="tx")]
    week = MERCHANT.stats(orders, days=7)["top_dishes"]
    top = [html.Div([html.Span(name), html.B(str(n))], className="r") for name, n in week] or \
        [html.Div("本週還沒有訂單。", className="tx")]
    unknown = [d for d in cat.store_dishes(store_id) if MerchantService.unknown_count(d)]
    alert = None
    if unknown:
        alert = html.Div([
            html.Div([html.B("補齊過敏原標註，讓更多客人看見你的餐點"),
                      html.Div(f"你有 {len(unknown)} 項餐點含「未確認」過敏原，對設定了過敏原的客人預設不顯示",
                               className="tx")]),
            dcc.Link("去補標註", href="/merchant/menu?tab=todo", className="b a"),
        ], className="pn row warn-pn")
    reviews = MERCHANT.open_reviews(store_id)
    if reviews:
        dish_ids = sorted({r["dish_id"] for r in reviews})
        alert = html.Div([alert, html.Div([
            html.Div([html.B("平台請你複核過敏原標註"),
                      html.Div(f"顧客回報 {len(dish_ids)} 道餐點的標註可能有誤，已先改為「未確認」並暫時隱藏", className="tx")]),
            dcc.Link("去複核", href=f"/merchant/menu/{dish_ids[0]}", className="b a"),
        ], className="pn row warn-pn")], className="stack")
    return kpis, chart, top, alert
