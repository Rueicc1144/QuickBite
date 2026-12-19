"""⑲ 例外：付款失敗（E07）。訂單尚未成立、沒有扣款；保留 15 分鐘，可換付款方式重新付款。"""
from datetime import datetime, timedelta

import dash
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import ORDERS, current_user_id
from services.orders import PAY_FAIL_REASONS, PAYMENT_HOLD_MIN, OrderError

dash.register_page(__name__, path_template="/pay/<order_id>", title="快行食客｜付款失敗")

PAYMENTS = ["Apple Pay", "LINE Pay", "信用卡"]


def layout(order_id=None, **_):
    try:
        o = ORDERS.get(order_id)
    except OrderError:
        return html.Div([ui.header(html.B("付款"), left=ui.back_button("/orders")),
                         html.Div("找不到這筆訂單。", className="bd m")])
    if o["user_id"] != current_user_id():
        return html.Div([ui.header(html.B("付款"), left=ui.back_button("/orders")),
                         html.Div("找不到這筆訂單。", className="bd m")])
    if o["status"] != "pending_payment":
        return html.Div([ui.header(html.B("付款"), left=ui.back_button("/orders")),
                         html.Div([html.Div(f"這筆訂單目前為「{o['status_label']}」，不需要再付款。", className="m"),
                                   dcc.Link("查看訂單", href=f"/order/{order_id}", className="b a wide")],
                                  className="bd")])
    deadline = datetime.fromisoformat(o["created_at"]) + timedelta(minutes=PAYMENT_HOLD_MIN)
    items = "、".join(f"{i['name']} ×{i['qty']}" for i in o["items"])
    first_dish = o["items"][0]["dish_id"]
    return html.Div([
        dcc.Store(id="pf-id", data=order_id),
        dcc.Location(id="pf-go", refresh=True),
        ui.header(html.B("確認訂單"), html.Span(className="spacer"), left=ui.back_button(f"/checkout/{first_dish}")),
        html.Div([
            html.Div([
                html.B("付款失敗", className="title"),
                html.Div(f"原因：{o['pay_fail_reason'] or '銀行拒絕'}", className="alert"),
                html.Div("訂單尚未成立，沒有扣款。若不確定，可到訂單頁查詢扣款狀態。", className="m"),
            ], className="sec"),
            html.Div([
                html.B("換個付款方式"),
                dcc.RadioItems(id="pf-method", options=PAYMENTS, value=o["payment_method"] or PAYMENTS[0],
                               className="list-radio", labelClassName="f"),
                html.Details([html.Summary("示範：模擬付款結果", className="m"),
                              dcc.RadioItems(id="pf-demo", options=["成功", *PAY_FAIL_REASONS], value="成功",
                                             className="chips", inline=True, labelClassName="c")],
                             className="demo-box demo-only"),
            ], className="sec"),
            html.Div([
                html.Div([html.Span(items), html.B(ui.price(o["total"]))], className="r"),
                html.Div(f"餐點{'與到店時間' if o['scenario'] == '商務內用' else ''}已保留到 "
                         f"{deadline:%H:%M}（{PAYMENT_HOLD_MIN} 分鐘），逾時需重新下單。", className="m"),
                html.Div(ui.tag(f"過敏備註：{o['allergy_note']}", "g")) if o["allergy_note"] else None,
            ], className="sec"),
            html.Div(id="pf-msg"),
        ], className="bd"),
        html.Div([html.Button("返回修改訂單", id="pf-back", className="b", n_clicks=0),
                  html.Button(f"重新付款 {ui.price(o['total'])}", id="pf-retry", className="b a needs-net", n_clicks=0)],
                 className="cta"),
    ])


@callback(Output("pf-go", "href"), Output("pf-msg", "children"),
          Input("pf-retry", "n_clicks"), Input("pf-back", "n_clicks"),
          State("pf-id", "data"), State("pf-method", "value"), State("pf-demo", "value"), prevent_initial_call=True)
def act(_r, _b, order_id, method, demo):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update, no_update
    o = ORDERS.get(order_id)
    if o["user_id"] != current_user_id():
        return no_update, html.Div("找不到這筆訂單。", className="alert")
    if ctx.triggered_id == "pf-back":
        ORDERS.abandon(order_id, user_id=current_user_id() or "-")    # 放棄這筆未付款的訂單，回確認訂單頁重新填
        return f"/checkout/{o['items'][0]['dish_id']}", None
    try:
        ok = demo in (None, "成功")
        ORDERS.pay(order_id, success=ok, fail_reason=None if ok else demo, payment_method=method)
    except OrderError as e:
        if e.code == "PAYMENT_FAILED":
            return no_update, html.Div(f"仍然付款失敗：{e.message}。可以換個付款方式再試。", className="alert")
        return no_update, html.Div(e.message, className="alert")
    return f"/order/{order_id}", None
