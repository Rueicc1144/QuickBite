"""⑦ 訂單追蹤（F01–F04）、⑬ 取消訂單、⑭ 取餐完成、⑱ 店家拒單。

以輪詢更新狀態；只顯示狀態，不顯示任何預估完成或等待時間。
"""
import dash
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import DEMO_USER_ID, ORDERS, location_of
from services import catalog as cat
from services.orders import CANCELLABLE, OrderError
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path_template="/order/<order_id>", title="快行食客｜訂單追蹤")

STEPS = [("placed", "已送出"), ("accepted", "已接單"), ("preparing", "製作中"), ("ready", "可取餐")]
STEP_INDEX = {"placed": 0, "accepted": 1, "preparing": 2, "ready": 3, "delivering": 3, "completed": 3}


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
    ])


def _steps(status):
    idx = STEP_INDEX.get(status, -1)
    return html.Div([html.Div(label, className="on" if i == idx else ("done" if i < idx else ""))
                     for i, (_, label) in enumerate(STEPS)], className="st4")


@callback(Output("od-body", "children"), Input("od-poll", "n_intervals"), Input("od-id", "data"),
          Input("od-msg", "children"), State("prefs", "data"))
def render(_n, order_id, _msg, prefs):
    try:
        o = ORDERS.get(order_id)
    except OrderError:
        return html.Div([ui.header(html.B("訂單追蹤"), left=ui.back_button("/orders")),
                         html.Div("找不到這筆訂單。", className="bd m")])
    store = cat.get_store(o["store_id"])
    loc = location_of(prefs)
    dist = haversine_m(loc["lat"], loc["lng"], store["lat"], store["lng"])
    items = "、".join(f"{i['name']} ×{i['qty']}" for i in o["items"])
    status = o["status"]

    head = html.Div([html.Div([html.B(f"訂單 {o['order_id']}"), html.Span(store["name"], className="m")],
                              className="r"),
                     html.Div(f"{items}・{ui.price(o['total'])}", className="m")], className="sec")
    body = [head]
    if status in ("rejected", "refunded", "cancelled", "expired"):
        # 拒單後會自動轉為已退款，要從狀態紀錄判斷原因
        title = "店家無法接這筆訂單" if "rejected" in ORDERS.history(order_id) else "訂單已取消"
        body.append(html.Div([html.B(title, style={"fontSize": "18px"}),
                              html.Div("款項已全額退回（模擬）。", className="m"),
                              dcc.Link("回首頁看其他餐點", href="/", className="b a wide")], className="sec"))
    elif status == "completed":
        body.append(html.Div([html.B("取餐完成，謝謝！", style={"fontSize": "18px"}),
                              html.Div(f"取餐碼 {o['pickup_code']} 已核銷。", className="m"),
                              dcc.Link("回首頁", href="/", className="b a wide")], className="sec"))
    else:
        body[0].children.append(_steps(status))
        body[0].children.append(html.Div(f"目前狀態：{o['status_label']}", className="status-line"))
        if dist is not None:
            body[0].children.append(html.Div(
                f"距離店家 {round(dist)} 公尺・步行約 {walking_minutes(dist)} 分（依目前地點計算）", className="m"))
        pickup = [html.Div("取餐碼", className="m center"), html.Div(o["pickup_code"] or "—", className="big"),
                  html.Div("QR／條碼（示範）", className="i qr"),
                  html.Div("到店出示取餐碼領取，不用現場點餐與結帳", className="m center")]
        if o["scenario"] == "商務內用":
            pickup.append(html.Div(f"商務內用：{o['arrival_time']} 到店・{o['party_size']} 位。"
                                   "席位保留 15 分鐘，報取餐碼即可入座", className="m center"))
        if o["scenario"] == "送至客戶處":
            pickup.append(html.Div(f"送至客戶處：{o['address']}（外送軌跡不在示範範圍內）", className="m center"))
        body.append(html.Div(pickup, className="sec"))
    if o["allergy_note"]:
        body.append(html.Div(ui.tag(f"過敏提醒：已通知店家{o['allergy_note']}，取餐時請再向店員確認", "g"),
                             className="sec"))
    can_cancel = status in CANCELLABLE
    body.append(html.Button("取消訂單", id="open-cancel", n_clicks=0, disabled=not can_cancel,
                            className="b" if can_cancel else "b dis"))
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
        ORDERS.cancel(order_id, user_id=DEMO_USER_ID)
    except OrderError as e:
        return html.Div(f"無法取消：{e.message}", className="alert toast")
    return html.Div("已取消訂單，款項全額退回（模擬）。", className="toast")
