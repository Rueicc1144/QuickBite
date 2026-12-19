"""⑤ 店家菜單頁（D01–D03）。"""
from dataclasses import replace

import dash
from dash import Input, Output, callback, dcc, html

from components import ui
from components.contact import contact_section
from components.state import location_of, to_prefs
from services import catalog as cat
from services.filtering import list_dishes
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path_template="/store/<store_id>", title="快行食客｜店家菜單")


def layout(store_id=None, **_):
    return html.Div([dcc.Store(id="sd-id", data=store_id), html.Div(id="sd-body")])


def _dish_row(d, partner):
    meta = ui.nutrition_line(d) + [html.Span(f"脂肪 {ui.fmt_num(d['fat_g'], 'g')}")] + \
        [ui.badge(k, t) for k, t in d["badges"]]
    blocked = ui.order_blocked_reason(d)
    if partner and blocked:
        action = html.Button(blocked, className="b dis", disabled=True)
    elif partner:
        action = dcc.Link("訂這份", href=f"/checkout/{d['dish_id']}", className="b a")
    else:
        action = dcc.Link("查看", href=f"/dish/{d['dish_id']}", className="b")
    return html.Div([
        dcc.Link([html.Div(html.Span("餐點圖片", className="ph"), className="i", style={"height": "110px"}),
                  html.B(d["name"]), html.Div(meta, className="m meta")],
                 href=f"/dish/{d['dish_id']}", className="card-link"),
        html.Div(ui.data_tags(d), className="tags"),
        html.Div([action, html.B(ui.price(d["price_twd"]), style={"fontSize": "18px"})], className="r"),
    ], className="sc")


@callback(Output("sd-body", "children"), Input("sd-id", "data"), Input("prefs", "data"))
def render(store_id, prefs):
    store = cat.get_store(store_id)
    if store is None:
        return html.Div([ui.header(html.B("找不到店家"), left=ui.back_button()),
                         html.Div("這家店不存在或已下架。", className="bd m")])
    loc, p = location_of(prefs), to_prefs(prefs)
    df = cat.dishes_with_store().query("store_id == @store_id")
    # 暫停接單時仍列出餐點供查看，按鈕改為「今日暫停接單」
    r = list_dishes(replace(p, include_real=True, favorites_only=False), loc, df=df.assign(accepting=True))
    for d in r.items:
        d["accepting"] = bool(store["accepting"])
    walk = walking_minutes(haversine_m(loc["lat"], loc["lng"], store["lat"], store["lng"]))
    allergens = "、".join(cat.ALLERGEN_LABEL[a] for a in p.allergens)
    if allergens:
        note = f"已依你的設定排除{allergens}" + ("，未確認的餐點不顯示。" if p.strict else "；「？」表示未確認，請自行判斷。")
    else:
        note = "尚未設定過敏原。"
    hidden = sum(r.excluded.values())
    tags = [ui.tag("示範資料", "demo")] if store["is_demo"] else []
    tags.append(ui.tag("合作店家・可預訂", "gs") if store["is_partner"] else ui.tag("僅供參考", "ref"))
    if store["is_partner"] and not store["accepting"]:
        tags.append(ui.tag("今日暫停接單", "g"))
    return html.Div([
        ui.header(html.B(store["name"], className="ellipsis"),
                  html.Span(ui.walk_text(walk), className="m"), left=ui.back_button(f"/map?store={store_id}")),
        html.Div([*tags, ui.fav_button(store_id, (prefs or {}).get("favorites"))], className="tags pad"),
        html.Div(contact_section(store), className="pad"),
        html.Div(note, className="m ok pad"),
        html.Div([
            *([_dish_row(d, store["is_partner"]) for d in r.items] or
              [html.Div("依你的條件，這家店目前沒有可顯示的餐點。", className="m")]),
            html.Div(f"另有 {hidden} 份因過敏原、預算或營養條件未顯示。", className="m") if hidden else None,
            html.Div(f"標註來源：{store['source_note'] or '—'}・{store['captured_on']}。{ui.SAFETY_NOTE}",
                     className="m"),
        ], className="bd"),
    ])
