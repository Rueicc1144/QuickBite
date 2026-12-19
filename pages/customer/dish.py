"""⑧ 餐點詳情（D04，合作店家）與 ㉓ 非合作店家餐點（D06）。"""
import dash
from dash import Input, Output, callback, dcc, html

from components import ui
from components.state import location_of, to_prefs
from services import catalog as cat
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path_template="/dish/<dish_id>", title="快行食客｜餐點詳情")


def layout(dish_id=None, **_):
    return html.Div([dcc.Store(id="dd-id", data=dish_id), html.Div(id="dd-body")])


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
    if not partner:
        body.append(html.Div([html.B("這家店尚未開放線上預訂"),
                              html.Div("資料來自公開菜單，價格與供應狀況以現場為準。你可以導航前往。",
                                       className="m")], className="sec muted"))
    if not d["is_demo"]:  # 示範資料的 price_note 是情境說明，不是價格說明
        body.append(html.Div(f"價格說明：{d['price_note'] or '—'}。價格以店家為準", className="m"))
    body += _nutrition_box(d)
    body.append(_allergen_section(d, p.allergens))
    # 店家確認標註（4-9）尚未實作，目前一律為「團隊標註」
    body.append(html.Div(f"標註來源：{d['allergen_basis']}・{d['captured_on']}・團隊標註。{ui.SAFETY_NOTE}",
                         className="m"))

    if partner:
        cta = dcc.Link(f"訂這份　{ui.price(d['price_twd'])}", href=f"/checkout/{d['dish_id']}", className="b a")
    else:
        cta = html.A("導航前往", href=ui.nav_url(d["address"]), target="_blank", rel="noopener", className="b a")
    return html.Div([
        ui.header(html.B("餐點詳情"), html.Span(className="spacer"), left=ui.back_button()),
        html.Div(body, className="bd"),
        html.Div(cta, className="cta"),
    ])
