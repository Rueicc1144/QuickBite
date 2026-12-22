"""⑦ 訂單追蹤（F01–F04）、⑬ 取消訂單、⑭ 取餐完成、⑱ 店家拒單。

以輪詢更新狀態；只顯示狀態，不顯示任何預估完成或等待時間。
"""
import time

import dash
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from dataclasses import replace

from components.contact import call_button, contact_info, nav_button
from components.state import ADMIN, MERCHANT, ORDERS, PICKUP_KEY, current_user_id, location_of, to_prefs
from services.pickup import make_token, qr_data_uri
from services import catalog as cat
from services.filtering import list_dishes
from services.orders import CANCELLABLE, PICKUP_TIMEOUT_MIN, OrderError
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path_template="/order/<order_id>", title="快行食客｜訂單追蹤")

STEPS = [("placed", "已送出"), ("accepted", "已接單"), ("preparing", "製作中"), ("ready", "可取餐")]
STEP_INDEX = {"placed": 0, "accepted": 1, "preparing": 2, "ready": 3, "delivering": 3, "completed": 3}
TERMINAL = ("completed", "cancelled", "rejected", "expired", "refunded", "no_show")


def layout(order_id=None, **_):
    return html.Div([
        dcc.Store(id="od-id", data=order_id),
        dcc.Interval(id="od-poll", interval=4000),
        html.Div(id="od-body"),
        html.Div([
            html.Div(id="cancel-backdrop", className="backdrop", n_clicks=0),
            html.Div([
                html.B("確定要取消這筆訂單嗎？", style={"fontSize": "18px"}),
                html.Div("店家接單前或剛接單時可免費取消，款項全額退回。店家開始製作後就不能取消。", className="m"),
                html.Div([html.Button("先不要", id="cancel-no", className="b", n_clicks=0),
                          html.Button("確定取消", id="cancel-yes", className="b a", n_clicks=0)],
                         className="cta flat"),
            ], className="sheet-panel"),
        ], id="cancel-sheet", className="sheet"),
        html.Div(id="od-msg"),
        html.Div(id="fb-done"),
    ])


def _qr(o):
    """F02 一次性 QR：短效簽章（約 10 分鐘），每 5 分鐘換一次，核銷後即失效。"""
    if not o.get("pickup_code"):
        return []
    now = (time.time() // 300) * 300          # 5 分鐘內產生同一個 QR，畫面輪詢時不會一直跳動
    token = make_token(PICKUP_KEY, o["order_id"], o["pickup_code"], now=now)
    return [html.Img(src=qr_data_uri(token), alt=f"取餐 QR，取餐碼 {o['pickup_code']}", className="qr-img"),
            html.Details([html.Summary("QR 內容（可貼到店家核銷欄）", className="m"),
                          html.Code(token, className="qr-text")], className="demo-box demo-only")]


def _alternatives(o, prefs):
    """⑱ 改點這些？：同店其他符合條件的餐點（店家還能接單時）＋附近其他合作店家的餐點。"""
    p, loc = to_prefs(prefs), location_of(prefs)
    reason = o.get("reject_reason")
    ordered = {i["dish_id"] for i in o["items"]}
    items = [d for d in list_dishes(replace(p, sort="推薦"), loc).items
             if d["is_partner"] and d["dish_id"] not in ordered and not ui.order_blocked_reason(d)]
    same = [d for d in items if d["store_id"] == o["store_id"]] if reason == "餐點售完" else []
    other = [d for d in items if d["store_id"] != o["store_id"]]
    picks = [(d, "同店・符合你的條件") for d in same[:1]] + \
        [(d, f"{ui.walk_text(d['walk_min']) or '附近'}・符合你的條件") for d in other[:2]]
    if not picks:
        return None
    rows = [html.Div([
        ui.dish_image(d, cls="alt-img"),
        html.Div([html.B(d["name"]), html.Div(f"{ui.price(d['price_twd'])}・{sub}", className="m")], className="grow"),
        dcc.Link("訂這份", href=f"/checkout/{d['dish_id']}", className="b a") if d["store_id"] == o["store_id"]
        else dcc.Link("查看", href=f"/dish/{d['dish_id']}", className="b"),
    ], className="alt-row") for d, sub in picks]
    return html.Div([html.B("改點這些？"), *rows], className="sec")


def _feedback(o):
    """⑭ 取餐完成與回饋：星等、過敏原標註是否正確（有誤會送到平台的標註回報）。"""
    review = ORDERS.get_review(o["order_id"])
    head = [html.Img(src="/assets/done_hero.svg", alt="", className="hero-icon center-block"),
            html.B("用餐愉快！", className="title center"),
            html.Div(f"取餐碼 {o['pickup_code']} 已核銷。", className="m center")]
    if review:
        return html.Div([*head, html.Div(f"已收到你的回饋：{'★' * review['rating']}{'☆' * (5 - review['rating'])}，謝謝！",
                                         className="toast"),
                         dcc.Link("回首頁", href="/", className="b a wide")], className="sec")
    allergen_opts = [{"label": label, "value": key} for key, label in cat.ALLERGENS]
    return html.Div([
        *head,
        html.B("這家店怎麼樣？"),
        dcc.RadioItems(id="fb-rating", options=[{"label": "★" * i, "value": i} for i in range(1, 6)], value=None,
                       className="chips stars", inline=True, labelClassName="c"),
        html.B("餐點的過敏原標註正確嗎？"),
        html.Div("幫我們把資料變準，也保護下一位使用者", className="m"),
        ui.segmented("fb-allergen-ok", ["正確", "有誤或不確定"], None),
        dcc.Dropdown(id="fb-allergen", options=allergen_opts, placeholder="哪一項有疑問？", searchable=False,
                     className="hidden"),
        dcc.Textarea(id="fb-comment", placeholder="說明（選填）", maxLength=300, className="f input area"),
        html.Div(id="fb-msg"),
        html.Div([dcc.Link("略過，回首頁", href="/", className="b"),
                  html.Button("送出回饋", id="fb-submit", className="b a", n_clicks=0)], className="cta flat"),
    ], className="sec")


def _steps(status):
    idx = STEP_INDEX.get(status, -1)
    return html.Div([html.Div(label, className="on" if i == idx else ("done" if i < idx else ""))
                     for i, (_, label) in enumerate(STEPS)], className="st4")


@callback(Output("od-body", "children"), Output("od-poll", "disabled"),
          Input("od-poll", "n_intervals"), Input("od-id", "data"),
          Input("od-msg", "children"), Input("fb-done", "children"), State("prefs", "data"))
def render(_n, order_id, _msg, _fb, prefs):
    uid = current_user_id()
    if not uid:
        return html.Div([ui.header(html.B("訂單追蹤"), left=ui.back_button("/orders")),
                         ui.login_prompt(f"/order/{order_id}")]), True
    try:
        o = ORDERS.get(order_id)
    except OrderError:
        o = None
    if o is None or o["user_id"] != uid:   # 只看得到自己的訂單
        return html.Div([ui.header(html.B("訂單追蹤"), left=ui.back_button("/orders")),
                         html.Div("找不到這筆訂單。", className="bd m")]), True
    return _render(o, prefs), o["status"] in TERMINAL   # 訂單結束後停止輪詢，避免回饋表單被重畫


def _seat_hold_text(store_id):
    """內用席位的遲到緩衝，從顧客填的到店時間起算，分鐘數由店家設定。"""
    minutes = int(MERCHANT.get_settings(store_id)["seat_hold_min"])
    return f"超過預計到店時間，席位保留 {minutes} 分鐘" if minutes else "超過預計到店時間，席位不保留"


def _render(o, prefs):
    order_id = o["order_id"]
    store = cat.get_store(o["store_id"])
    loc = location_of(prefs)
    dist = haversine_m(loc["lat"], loc["lng"], store["lat"], store["lng"])
    items = "、".join(f"{i['name']} ×{i['qty']}" for i in o["items"])
    status = o["status"]

    head = html.Div([html.Div([html.B(f"訂單 {o['order_id']}"), html.Span(store["name"], className="m")],
                              className="r"),
                     html.Div(f"{items}・{ui.price(o['total'])}", className="m")], className="sec")
    body = [head]
    history = ORDERS.history(order_id) if status in TERMINAL else []
    if "rejected" in history:
        reason = o.get("reject_reason") or "店家忙碌"
        body.insert(0, html.Div([
                                 html.B(f"{store['name']} 無法接單"),
                                 html.Div(f"原因：{reason}，款項會退回", className="m")], className="push"))
        body.append(html.Div([html.B("店家無法接單", className="title"),
                              html.Div(f"原因：{reason}", className="alert"),
                              html.Div(f"已付款項將全額退回 {o['payment_method'] or '原付款方式'}"
                                       "，退款進度可在訂單查看。", className="m")], className="sec"))
        body.append(_alternatives(o, prefs))
        body.append(dcc.Link("回首頁看更多", href="/", className="b wide"))
    elif status in ("cancelled", "refunded", "expired"):
        paid = "placed" in history
        title = "訂單已逾時" if status == "expired" else "訂單已取消"
        note = "款項已全額退回（模擬）。" if paid else "這筆訂單沒有完成付款，沒有扣款。"
        body.append(html.Div([html.B(title, className="title"), html.Div(note, className="m"),
                              dcc.Link("回首頁看其他餐點", href="/", className="b a wide")], className="sec"))
    elif status == "no_show":
        body.append(html.Div([html.B("未取餐", className="title"),
                              html.Div(f"可取餐後超過 {PICKUP_TIMEOUT_MIN} 分鐘未到店取餐，訂單已結束，依規定不退款。"
                                       "如有特殊狀況請聯絡店家。", className="m"),
                              dcc.Link("回首頁", href="/", className="b a wide")], className="sec"))
    elif status == "pending_payment":
        body.append(html.Div([html.B("尚未完成付款"), html.Div("訂單尚未成立，沒有扣款。", className="m"),
                              dcc.Link("繼續付款", href=f"/pay/{order_id}", className="b a wide")], className="sec"))
    elif status == "completed":
        body.append(_feedback(o))
    else:
        body[0].children.append(_steps(status))
        body[0].children.append(html.Div(f"目前狀態：{o['status_label']}", className="status-line"))
        if dist is not None:
            body[0].children.append(html.Div(
                f"距離店家 {round(dist)} 公尺・步行約 {walking_minutes(dist)} 分（依目前地點計算）", className="m"))
        pickup = [html.Div("取餐碼", className="m center"), html.Div(o["pickup_code"] or "—", className="big"),
                  *_qr(o),
                  html.Div("到店出示取餐碼或 QR 領取，不用現場點餐與結帳", className="m center")]
        if o["scenario"] == "商務內用":
            pickup.append(html.Div(f"商務內用：{o['arrival_time']} 到店・{o['party_size']} 位。"
                                   f"{_seat_hold_text(o['store_id'])}，報取餐碼即可入座", className="m center"))
        if o["scenario"] == "送至客戶處":
            pickup.append(html.Div(f"送至客戶處：{o['address']}", className="m center"))
        if status == "ready":
            pickup.append(html.Div(f"請在可取餐後 {PICKUP_TIMEOUT_MIN} 分鐘內到店，逾時視為未取餐、不退款", className="m center"))
        body.append(html.Div(pickup, className="sec"))
    if o["allergy_note"]:
        body.append(html.Div(ui.tag(f"過敏提醒：已通知店家{o['allergy_note']}，取餐時請再向店員確認", "g"),
                             className="sec"))
    if status not in TERMINAL and status != "pending_payment":   # F03 聯絡與導航
        info = contact_info(store)
        body.append(html.Div([call_button(info), nav_button(info)], className="fl two-btn"))
    can_cancel = status in CANCELLABLE
    hide_cancel = status in TERMINAL or status == "pending_payment"
    body.append(html.Button("取消訂單", id="open-cancel", n_clicks=0, disabled=not can_cancel,
                            className="hidden" if hide_cancel else ("b" if can_cancel else "b dis")))
    if status in ("preparing", "ready"):
        body.append(html.Div("店家已開始製作，無法取消；如有問題請聯絡店家。", className="m"))
    return html.Div([
        ui.header(html.B("訂單追蹤"), ui.tag(o["scenario"], "g"), left=ui.back_button("/orders")),
        html.Div(body, className="bd"),
    ])


@callback(Output("cancel-sheet", "className"), Input("open-cancel", "n_clicks"),
          Input("cancel-no", "n_clicks"), Input("cancel-backdrop", "n_clicks"), Input("cancel-yes", "n_clicks"),
          prevent_initial_call=True)
def toggle_cancel(*_):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    return "sheet open" if ctx.triggered_id == "open-cancel" else "sheet"


@callback(Output("od-msg", "children"), Input("cancel-yes", "n_clicks"), State("od-id", "data"),
          prevent_initial_call=True)
def do_cancel(n, order_id):
    if not n:
        return no_update
    try:
        ORDERS.cancel(order_id, user_id=current_user_id() or "-")
    except OrderError as e:
        return html.Div(f"無法取消：{e.message}", className="alert toast")
    return html.Div("已取消訂單，款項全額退回（模擬）。", className="toast")


@callback(Output("fb-allergen", "className"), Input("fb-allergen-ok", "value"), prevent_initial_call=True)
def _toggle_allergen(ok):
    return "" if ok == "有誤或不確定" else "hidden"


@callback(Output("fb-msg", "children"), Output("fb-done", "children"), Input("fb-submit", "n_clicks"),
          State("od-id", "data"), State("fb-rating", "value"), State("fb-allergen-ok", "value"),
          State("fb-allergen", "value"), State("fb-comment", "value"), prevent_initial_call=True)
def submit_feedback(n, order_id, rating, ok, allergen, comment):
    if not n:
        return no_update, no_update
    if not rating:
        return html.Div("請先選擇星等", className="alert"), no_update
    if ok == "有誤或不確定" and not allergen:
        return html.Div("請選擇哪一項過敏原標註有疑問", className="alert"), no_update
    try:
        ORDERS.submit_review(order_id, current_user_id() or "-", int(rating), comment,
                             allergen_ok=None if ok is None else ok == "正確")
        if ok == "有誤或不確定":
            for item in ORDERS.get(order_id)["items"]:   # 送到平台的過敏原標註回報（A4）
                ADMIN.submit_report(item["dish_id"], allergen, comment)
    except OrderError as e:
        return html.Div(e.message, className="alert"), no_update
    return None, "done"
