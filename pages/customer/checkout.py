"""⑥ 確認訂單（E01–E06）：用餐情境、份數、過敏備註、付款（模擬）、發票。"""
import uuid

import dash
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import ORDERS, current_user_id, merged
from services import catalog as cat
from services.orders import PAY_FAIL_REASONS, SCENARIOS, OrderError, allergy_note_for, compute_amount

dash.register_page(__name__, path_template="/checkout/<dish_id>", title="快行食客｜確認訂單")

PAYMENTS = ["Apple Pay", "LINE Pay", "信用卡"]
DEMO_PAY_RESULTS = ["成功", *PAY_FAIL_REASONS]
# 商務內用的到店時間：午餐時段每 15 分鐘一格（Dash 4 的 dcc.Input 不支援 type="time"）
ARRIVAL_TIMES = [f"{h:02d}:{m:02d}" for h in range(11, 15) for m in (0, 15, 30, 45)]


def layout(dish_id=None, **_):
    d = cat.get_dish(dish_id) if dish_id else None
    if d is None:
        return html.Div([ui.header(html.B("確認訂單"), left=ui.back_button()),
                         html.Div("找不到餐點。", className="bd m")])
    if not d["is_partner"]:
        return html.Div([ui.header(html.B("確認訂單"), left=ui.back_button(f"/dish/{dish_id}")),
                         html.Div("這家店尚未開放線上預訂，只能查看與導航。", className="bd m")])
    if ui.order_blocked_reason(d):
        return html.Div([ui.header(html.B("確認訂單"), left=ui.back_button(f"/dish/{dish_id}")),
                         html.Div(f"{ui.order_blocked_reason(d)}，目前不能線上預訂。", className="bd m")])
    return html.Div([
        dcc.Store(id="co-dish", data=dish_id),
        dcc.Store(id="co-key", data=uuid.uuid4().hex),   # 防重複送單
        dcc.Store(id="co-qty", data=1),
        dcc.Location(id="co-redirect"),
        ui.header(html.B("確認訂單"), html.Span(className="spacer"), left=ui.back_button(f"/dish/{dish_id}")),
        html.Div("目前是訪客：按「確認送出」時會先請你登入或註冊，已填的內容需重新確認。", className="banner")
        if not current_user_id() else None,
        html.Div([
            html.Div([
                html.B("用餐情境"),
                ui.segmented("co-scenario", list(SCENARIOS), "個人外帶"),
                html.Div([html.Div([html.Span("到店時間"),
                                    dcc.Dropdown(id="co-time", options=ARRIVAL_TIMES, value="12:15", clearable=False,
                                                 searchable=False, className="time-dd")],
                                   className="f"),
                          html.Div([html.Span("人數"),
                                    dcc.Input(id="co-party", type="number", min=1, max=20, value=2,
                                              className="inline-input")], className="f")],
                         id="co-dinein", className="stack hidden"),
                html.Div([html.Div([html.Span("送餐地址"),
                                    dcc.Input(id="co-address", type="text", placeholder="客戶公司地址",
                                              className="inline-input wide-input")], className="f"),
                          html.Div(f"外送費 NT$50（外送軌跡不在示範範圍內）", className="m")],
                         id="co-delivery", className="stack hidden"),
                html.Div("提前下單：請在預計到店前送出，到店出示取餐碼領取。", className="m"),
            ], className="sec"),
            html.Div([
                html.Div([html.B(d["name"]), html.Span(f"單價 {ui.price(d['price_twd'])}", className="m")],
                         className="r"),
                html.Div([html.Span("份數"),
                          html.Div([html.Button("−", id="co-minus", className="b sq", n_clicks=0,
                                                **{"aria-label": "減少一份"}),
                                    html.B(id="co-qty-label", className="qty"),
                                    html.Button("＋", id="co-plus", className="b sq", n_clicks=0,
                                                **{"aria-label": "增加一份"})], className="stepper"),
                          html.B(id="co-line")], className="r"),
                html.Div(id="co-allergy"),
                html.Div(ui.tag("示範資料", "demo")) if d["is_demo"] else None,
            ], className="sec"),
            html.Div([html.B("支付方式（示範：模擬付款）"),
                      dcc.RadioItems(id="co-pay", options=PAYMENTS, value="Apple Pay", className="list-radio",
                                     labelClassName="f"),
                      html.Details([
                          html.Summary("示範：模擬付款結果", className="m"),
                          dcc.RadioItems(id="co-demo-pay", options=DEMO_PAY_RESULTS, value="成功",
                                         className="chips", inline=True, labelClassName="c"),
                          html.Div("只用來展示付款失敗畫面；正式版由支付業者回傳結果。", className="m"),
                      ], className="demo-box")], className="sec"),
            html.Div([html.B("發票"),
                      ui.segmented("co-inv", ["手機載具", "統編"], "手機載具"),
                      html.Div([html.Span("統一編號"),
                                dcc.Input(id="co-taxid", type="text", inputMode="numeric", maxLength=8,
                                          placeholder="8 碼", className="inline-input")],
                               id="co-taxid-row", className="f hidden"),
                      html.Div(id="co-taxid-hint", className="m")], className="sec"),
            html.Div([html.Div([html.Span("小計"), html.Span(id="co-sub")], className="r m"),
                      html.Div([html.Span("外送費"), html.Span(id="co-fee")], className="r m"),
                      html.Div([html.B("應付", className="big-t"), html.B(id="co-total", className="big-t")],
                               className="r")], className="sec"),
            html.Div(id="co-error"),
        ], className="bd"),
        html.Div(html.Button(id="co-submit", className="b a needs-net", n_clicks=0), className="cta"),
    ])


@callback(Output("co-qty", "data"), Input("co-minus", "n_clicks"), Input("co-plus", "n_clicks"),
          State("co-qty", "data"), prevent_initial_call=True)
def qty(_m, _p, q):
    q = q or 1
    return max(1, q - 1) if ctx.triggered_id == "co-minus" else min(20, q + 1)


@callback(Output("co-dinein", "className"), Output("co-delivery", "className"),
          Output("co-taxid-row", "className"), Input("co-scenario", "value"), Input("co-inv", "value"))
def toggle_fields(scenario, inv):
    return ("stack" if scenario == "商務內用" else "stack hidden",
            "stack" if scenario == "送至客戶處" else "stack hidden",
            "f" if inv == "統編" else "f hidden")


@callback(Output("co-qty-label", "children"), Output("co-line", "children"), Output("co-sub", "children"),
          Output("co-fee", "children"), Output("co-total", "children"), Output("co-submit", "children"),
          Output("co-allergy", "children"), Output("co-taxid-hint", "children"),
          Input("co-qty", "data"), Input("co-scenario", "value"), Input("co-taxid", "value"),
          Input("co-inv", "value"), State("co-dish", "data"), State("prefs", "data"))
def summary(q, scenario, taxid, inv, dish_id, prefs):
    d = cat.get_dish(dish_id)
    sub, fee, total = compute_amount([(int(d["price_twd"]), q)], scenario)
    allergens = merged(prefs)["allergens"]
    note = allergy_note_for(allergens)
    conflicts = [cat.ALLERGEN_LABEL[a] for a in allergens if d[f"allergen_{a}"] == cat.CONTAINS]
    allergy = []
    if note:
        allergy.append(ui.tag(f"過敏備註（自動帶入）：{note}，送出後通知店家", "g"))
    if conflicts:
        allergy.append(html.Div(f"⚠ 這道餐點標註含有{'、'.join(conflicts)}。", className="alert"))
        allergy.append(dcc.Checklist(id="co-ack", options=[{"label": "我了解這道餐點含有我的過敏原，仍要訂購",
                                                            "value": "ack"}], value=[], className="ack"))
    else:
        allergy.append(dcc.Checklist(id="co-ack", options=[], value=[], className="hidden"))
    hint = "8 碼數字，送出前自動檢查"
    if inv == "統編" and taxid and not (taxid.isdigit() and len(taxid) == 8):
        hint = "⚠ 統一編號需為 8 碼數字"
    return (str(q), ui.price(sub), ui.price(sub), ui.price(fee), ui.price(total), f"確認送出 {ui.price(total)}",
            allergy, hint)


@callback(Output("co-redirect", "href"), Output("co-error", "children"),
          Input("co-submit", "n_clicks"),
          State("co-dish", "data"), State("co-key", "data"), State("co-qty", "data"),
          State("co-scenario", "value"), State("co-time", "value"), State("co-party", "value"),
          State("co-address", "value"), State("co-pay", "value"), State("co-inv", "value"),
          State("co-taxid", "value"), State("co-ack", "value"), State("prefs", "data"),
          State("co-demo-pay", "value"), prevent_initial_call=True)
def submit(n, dish_id, key, q, scenario, time_, party, address, pay, inv, taxid, ack, prefs, demo_pay):
    if not n:
        return no_update, no_update
    uid = current_user_id()
    if not uid:   # A05：訪客下單時要求登入，偏好會合併到帳號
        return f"/login?next=/checkout/{dish_id}", None
    d = cat.get_dish(dish_id)
    try:
        order = ORDERS.create(
            uid, d["store_id"], [{"dish_id": dish_id, "qty": q}], scenario,
            user_allergens=merged(prefs)["allergens"], allergen_ack="ack" in (ack or []),
            idempotency_key=key,
            arrival_time=time_ if scenario == "商務內用" else None,
            party_size=party if scenario == "商務內用" else None,
            address=address if scenario == "送至客戶處" else None,
            payment_method=pay, invoice_type=inv, invoice_value=taxid if inv == "統編" else None)
        if order["status"] == "pending_payment":
            try:
                ok = demo_pay in (None, "成功")
                order = ORDERS.pay(order["order_id"], success=ok, fail_reason=None if ok else demo_pay)
            except OrderError as e:
                if e.code == "PAYMENT_FAILED":
                    return f"/pay/{order['order_id']}", None     # ⑲ 付款失敗：訂單保留，沒有扣款
                raise
    except OrderError as e:
        return no_update, html.Div(f"無法送出：{e.message}", className="alert")
    return f"/order/{order['order_id']}", None
