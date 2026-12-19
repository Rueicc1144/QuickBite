"""⑧ 餐點詳情（D04，合作店家）與 ㉓ 非合作店家餐點（D06），含「回報資料有誤」（D08）。"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.contact import call_button, contact_info
from components.state import ADMIN, MERCHANT, location_of, merged, to_prefs
from services.orders import OrderError
from services import catalog as cat
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path_template="/dish/<dish_id>", title="快行食客｜餐點詳情")


REPORT_OPTIONS = [{"label": label, "value": key} for key, label in cat.ALLERGENS] + \
    [{"label": "共用設備／交叉接觸", "value": "cross_contact"}]


def layout(dish_id=None, **_):
    report = ui.sheet("report-sheet", "回報資料有誤", [
        html.Div("哪一項標註可能有誤？", className="m"),
        dcc.Dropdown(id="rp-allergen", options=REPORT_OPTIONS, placeholder="選擇過敏原", searchable=False),
        dcc.Textarea(id="rp-desc", placeholder="說明（選填，匿名送出，最多 300 字）", maxLength=300,
                     className="f input area"),
        html.Div(id="rp-result"),
        html.Button("送出回報", id="rp-submit", className="b a", n_clicks=0),
        html.Div("平台會優先處理；有疑慮時會先改為「未確認」並暫時隱藏，寧可少顯示也不誤導過敏的顧客。", className="m"),
    ])
    return html.Div([dcc.Store(id="dd-id", data=dish_id), html.Div(id="dd-body"), report])


def _nutrition_box(d):
    def cell(v, label, unit="g"):
        return html.Div([html.B(ui.fmt_num(v, unit) if unit else ui.fmt_num(v)), label])
    box = html.Div([cell(d["protein_g"], "蛋白質"), cell(d["kcal"], "kcal", ""),
                    cell(d["fat_g"], "脂肪"), cell(d["carb_g"], "碳水")], className="bx")
    note = html.Div(f"營養來源：{d['nutrition_source']}" +
                    ("（營養未標示，不估算）" if not d["has_nutrition"] else "") +
                    ("；「—」表示店家未標示此項" if d["has_nutrition"] and
                     not all(ui.is_num(d[c]) for c in cat.NUTRITION_COLS) else ""), className="m")
    return [box, note]


def _allergen_section(d, user_allergens):
    rows = []
    for key, label in cat.ALLERGENS:
        mine = key in user_allergens
        rows.append(html.Div([html.Span([label, html.Span("（你的過敏原）", className="mine") if mine else None]),
                              ui.allergen_state_view(d[f"allergen_{key}"])],
                             className="r mine-row" if mine else "r"))
    cc = d["cross_contact"]
    cc_known = cc != cat.UNKNOWN
    rows.append(html.Div([html.Span("共用設備／交叉接觸"),
                          html.Span(f"⚠ {cc}", className="g") if cc_known else html.Span("？ 未確認", className="m")],
                         className="r"))
    conflicts = [cat.ALLERGEN_LABEL[a] for a in user_allergens if d[f"allergen_{a}"] == cat.CONTAINS]
    unknown = [cat.ALLERGEN_LABEL[a] for a in user_allergens if d[f"allergen_{a}"] == cat.UNKNOWN]
    alerts = []
    if conflicts:
        alerts.append(html.Div(f"⚠ 這道餐點含有你的過敏原：{'、'.join(conflicts)}", className="alert"))
    if cc_known:
        alerts.append(html.Div(f"⚠ 交叉接觸：{cc}。嚴重過敏者請向店家確認", className="alert"))
    if unknown:
        alerts.append(html.Div(f"？ {'、'.join(unknown)}未確認：沒有標註依據，不代表不含", className="alert soft"))
    mine = "、".join(cat.ALLERGEN_LABEL[a] for a in user_allergens) or "未設定"
    return html.Div([
        html.B("過敏原標註"), *alerts, *rows,
        html.Div(f"圖示加文字，不只靠顏色區分。你的過敏原：{mine}。共用廚房或油炸鍋可能有微量接觸，"
                 "嚴重過敏者請向店家確認", className="m"),
    ], className="sec")


@callback(Output("dd-body", "children"), Input("dd-id", "data"), Input("prefs", "data"))
def render(dish_id, prefs):
    d = cat.get_dish(dish_id)
    if d is None:
        return html.Div([ui.header(html.B("找不到餐點"), left=ui.back_button()),
                         html.Div("這道餐點不存在或已下架。", className="bd m")])
    p, loc = to_prefs(prefs), location_of(prefs)
    d["walk_min"] = walking_minutes(haversine_m(loc["lat"], loc["lng"], d["lat"], d["lng"]))
    partner = d["is_partner"]
    tags = [ui.store_chip(d)]
    tags.append(ui.tag("合作店家・可預訂", "gs") if partner else ui.tag("僅供參考", "ref"))
    if d["is_demo"]:
        tags.append(ui.tag("示範資料", "demo"))

    body = [
        html.Div(html.Span("餐點圖片", className="ph"), className="i", style={"height": "180px"}),
        html.Div([html.B(d["name"], className="title"), html.B(ui.price(d["price_twd"]), className="title")],
                 className="r"),
        html.Div(tags, className="tags"),
    ]
    if partner and ui.order_blocked_reason(d):   # ㉒ 例外：暫停接單／已打烊／售完（D05）
        hours = MERCHANT.get_settings(d["store_id"])
        wd, sat = hours["hours_weekday"], hours["hours_sat"]
        body.append(html.Div([
            html.B("目前無法預訂", className="title"),
            html.Div(ui.order_blocked_reason(d), className="alert soft"),
            html.Div(f"營業時間　週一至週五 {wd[0]}–{wd[1]}・週六 {sat[0]}–{sat[1]}"
                     f"{'・週日公休' if hours['sunday_closed'] else ''}", className="m"),
            html.Div("營養與過敏原標註仍可查看。「開店時通知我」示範版只會記住你的選擇，不會真的推播。", className="m"),
        ], className="sec muted"))
    if d.get("description"):
        body.append(html.Div(d["description"], className="m"))
    if not partner:   # D06：只讀版詳情，提供電話與導航
        info = contact_info(cat.get_store(d["store_id"]))
        body.append(html.Div([html.B("這家店尚未開放線上預訂"),
                              html.Div("資料來自公開菜單，價格與供應狀況以現場為準。你可以打電話詢問或導航前往。",
                                       className="m"),
                              html.Div([call_button(info, "撥打電話")], className="fl")], className="sec muted"))
    if not d["is_demo"]:  # 示範資料的 price_note 是情境說明，不是價格說明
        body.append(html.Div(f"價格說明：{d['price_note'] or '—'}。價格以店家為準", className="m"))
    body += _nutrition_box(d)
    body.append(_allergen_section(d, p.allergens))
    if d.get("store_confirmed_on"):
        source = f"店家確認・{d['store_confirmed_on']}。依標註結果過濾；嚴重過敏者請向店家再確認。"
    else:
        source = f"{d['allergen_basis']}・團隊標註・{d['captured_on']}。{ui.SAFETY_NOTE}"
    body.append(html.Div([f"標註來源：{source}　",
                          html.Button("回報資料有誤", id="open-report", className="linkish", n_clicks=0)],
                         className="m"))

    blocked = ui.order_blocked_reason(d)
    if partner and blocked:
        notified = d["store_id"] in merged(prefs).get("notify_stores", [])
        cta = [html.Button("目前無法預訂", className="b dis", disabled=True),
               html.Button("已設定開店通知 ✓" if notified else "開店時通知我",
                           id={"type": "notify-store", "store": d["store_id"]}, n_clicks=0,
                           className="b on-btn" if notified else "b")]
    elif partner:
        cta = dcc.Link(f"訂這份　{ui.price(d['price_twd'])}", href=f"/checkout/{d['dish_id']}", className="b a")
    else:
        cta = html.A("導航前往", href=ui.nav_url(d["address"]), target="_blank", rel="noopener", className="b a")
    return html.Div([
        ui.header(html.B("餐點詳情"), ui.fav_button(d["store_id"], merged(prefs).get("favorites")),
                  left=ui.back_button()),
        html.Div(body, className="bd"),
        html.Div(cta, className="cta"),
        html.Div(id="notify-msg"),
    ])


@callback(Output("report-sheet", "className"), Input("open-report", "n_clicks"),
          Input("report-sheet-close", "n_clicks"), Input("report-sheet-backdrop", "n_clicks"),
          prevent_initial_call=True)
def toggle_report(*_):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    return "sheet open" if ctx.triggered_id == "open-report" else "sheet"


@callback(Output("rp-result", "children"), Input("rp-submit", "n_clicks"),
          State("dd-id", "data"), State("rp-allergen", "value"), State("rp-desc", "value"),
          prevent_initial_call=True)
def submit_report(n, dish_id, allergen, desc):
    if not n:
        return no_update
    try:
        ADMIN.submit_report(dish_id, allergen, desc)
    except OrderError as e:
        return html.Div(e.message, className="alert")
    return html.Div("✓ 已收到回報，謝謝你。平台處理後會更新標註。", className="toast")


@callback(Output("prefs", "data", allow_duplicate=True),
          Input({"type": "notify-store", "store": ALL}, "n_clicks"), State("prefs", "data"),
          prevent_initial_call=True)
def toggle_notify(_clicks, prefs):
    """開店時通知我：只記在使用者的瀏覽器，示範版不會真的推播。"""
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    m = merged(prefs)
    sid = ctx.triggered_id["store"]
    stores = list(m.get("notify_stores") or [])
    stores = [s for s in stores if s != sid] if sid in stores else stores + [sid]
    return {**m, "notify_stores": stores}
