"""M7 店家設定：店家資料、營業時間、接單設定、通知。"""
import dash
from dash import Input, Output, State, callback, dcc, html, no_update

from components import merchant_ui as mui
from components import ui
from components.state import MERCHANT
from services import catalog as cat
from services.orders import OrderError

dash.register_page(__name__, path="/merchant/settings", title="快行食客｜店家設定")

TIMES = [f"{h:02d}:{m:02d}" for h in range(6, 23) for m in (0, 30)]


def _hours(prefix, value):
    return html.Div([
        dcc.Dropdown(id=f"{prefix}-from", options=TIMES, value=value[0], clearable=False, className="time-dd"),
        html.Span("–"),
        dcc.Dropdown(id=f"{prefix}-to", options=TIMES, value=value[1], clearable=False, className="time-dd"),
    ], className="fl")


def layout(**_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    store = cat.get_store(acc["store_id"])
    s = MERCHANT.get_settings(acc["store_id"])
    tools = html.Button("儲存設定", id="mst-save", className="b a", n_clicks=0)
    return mui.shell("settings", html.B("店家設定", className="tb-title"), [
        html.Div(id="mst-msg"),
        html.Div([
            html.Div([
                html.B("店家資料"),
                html.Div([html.Span("店名", className="tx"), html.B(store["name"])], className="r"),
                html.Div([html.Span("地址", className="tx"), html.Span(store["address"])], className="r"),
                html.Div([html.Span("地圖定位", className="tx"),
                          html.Span(f"{store['lat']:.4f}, {store['lng']:.4f}" if ui.is_num(store["lat"]) else "尚無座標")],
                         className="r"),
                html.Div("店名、地址與定位變更需由平台審核，請聯絡管理員（示範版未開放）。", className="tx"),
                html.Div([html.Label("聯絡電話", htmlFor="mst-phone", className="tx"),
                          dcc.Input(id="mst-phone", value=s["phone"], className="f input", placeholder="07-xxxxxxx")],
                         className="fld"),
            ], className="pn"),
            html.Div([
                html.B("營業時間"),
                html.Div([html.Span("週一至週五"), _hours("mst-wd", s["hours_weekday"])], className="r"),
                html.Div([html.Span("週六"), _hours("mst-sat", s["hours_sat"])], className="r"),
                ui.switch("mst-sun", "週日公休", "", s["sunday_closed"]),
                html.Div("營業時間外，顧客端不顯示「訂這份」（示範版尚未依營業時間限制下單，以免 demo 時段無法操作）。",
                         className="tx"),
            ], className="pn"),
        ], className="g11"),
        html.Div([
            html.Div([
                html.B("接單設定"),
                html.Div("暫停接單：用上方的「接單中」開關，切換後立即生效，顧客端會顯示「今日暫停接單」。", className="tx"),
                html.Div([html.Div([html.B("商務內用席位保留"), html.Div("到店後保留席位的分鐘數", className="tx")]),
                          html.Div([dcc.Input(id="mst-hold", type="number", min=0, max=60, value=s["seat_hold_min"],
                                              className="f input num"), html.Span("分")], className="fl")],
                         className="r"),
                html.Div([html.Div([html.B("每個時段最多接單數"), html.Div("示範版僅記錄，尚未限制", className="tx")]),
                          html.Div([dcc.Input(id="mst-max", type="number", min=1, max=200, value=s["max_per_slot"],
                                              className="f input num"), html.Span("單")], className="fl")],
                         className="r"),
            ], className="pn"),
            html.Div([
                html.B("帳號與通知"),
                html.Div([html.Span("員工帳號"), html.Button("管理（示範版未開放）", className="b dis", disabled=True)],
                         className="r"),
                ui.switch("mst-sound", "新訂單通知（聲音＋推播）", "", s["notify_sound"]),
                ui.switch("mst-weekly", "每週統計報表 Email", "", s["weekly_report"]),
                html.B("合作與資料"),
                html.Div([html.Span("資料使用與合作條款"), html.Span("›")], className="r"),
                html.Div([html.Span("退出合作"), html.Button("申請（示範版未開放）", className="b dis", disabled=True)],
                         className="r"),
            ], className="pn"),
        ], className="g11"),
    ], acc, tools)


@callback(Output("mst-msg", "children"), Input("mst-save", "n_clicks"),
          State("mst-phone", "value"), State("mst-wd-from", "value"), State("mst-wd-to", "value"),
          State("mst-sat-from", "value"), State("mst-sat-to", "value"), State("mst-sun", "value"),
          State("mst-hold", "value"), State("mst-max", "value"),
          State("mst-sound", "value"), State("mst-weekly", "value"), prevent_initial_call=True)
def save(n, phone, wd1, wd2, sa1, sa2, sun, hold, mx, sound, weekly):
    store_id = mui.require_store()
    if not n:
        return no_update
    if wd1 >= wd2 or sa1 >= sa2:
        return html.Div("⚠ 營業結束時間需晚於開始時間", className="alert slim")
    try:
        MERCHANT.save_settings(store_id, {
            "phone": (phone or "").strip(), "hours_weekday": [wd1, wd2], "hours_sat": [sa1, sa2],
            "sunday_closed": bool(sun), "seat_hold_min": int(hold or 0),
            "max_per_slot": int(mx or 0), "notify_sound": bool(sound), "weekly_report": bool(weekly)})
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert slim")
    return html.Div("✓ 已儲存設定。", className="toast slim")
