"""⑰ 我的收藏（B07）。收藏的店家可在首頁篩選面板開啟「只看收藏店家」。

收藏存在使用者偏好（瀏覽器；登入時同步到帳號）。本模組也註冊全站共用的「收藏／取消收藏」回呼。
"""
from dataclasses import replace

import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import location_of, merged, to_prefs
from services import catalog as cat
from services.filtering import list_dishes
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path="/favorites", title="快行食客｜我的收藏")

layout = html.Div([
    ui.header(html.B("我的收藏"), html.Span(className="spacer"), left=ui.back_button("/me")),
    html.Div("收藏的店家可在首頁的篩選面板開啟「只看收藏店家」。", className="m pad"),
    html.Div(id="fv-body", className="bd"),
])


def store_summary(s: dict, prefs) -> dict:
    """店家的星等、步行時間、符合使用者條件的餐點數。"""
    loc = location_of(prefs)
    walk = walking_minutes(haversine_m(loc["lat"], loc["lng"], s["lat"], s["lng"]))
    df = cat.dishes_with_store().query("store_id == @s['store_id']")
    n = len(list_dishes(replace(to_prefs(prefs), include_real=True, favorites_only=False), loc, df=df).items)
    return {"walk": walk, "matches": n}


@callback(Output("fv-body", "children"), Input("prefs", "data"))
def render(prefs):
    favs = merged(prefs).get("favorites") or []
    stores = [s for s in (cat.get_store(sid) for sid in favs) if s and not s.get("suspended")]
    if not stores:
        return [html.Div("還沒有收藏的店家。在店家菜單或餐點詳情按「♡ 收藏店家」即可加入。", className="m"),
                dcc.Link("去首頁找餐點", href="/", className="b a wide")]
    cards = []
    for s in stores:
        info = store_summary(s, prefs)
        sub = ui.rating_text(s["rating"]) + (f"・步行 {info['walk']} 分" if info["walk"] is not None else "")
        cards.append(html.Div([
            html.Div([html.B(s["name"]), ui.fav_button(s["store_id"], favs)], className="r"),
            html.Div(sub, className="m"),
            html.Div(f"符合你條件的餐點 {info['matches']} 份" if info["matches"] else "目前沒有符合你條件的餐點",
                     className="m"),
            html.Div([ui.tag("可預訂", "gs") if s["is_partner"] else ui.tag("僅供參考", "ref"),
                      ui.tag("示範資料", "demo") if s["is_demo"] else None], className="tags"),
            dcc.Link("查看店家菜單", href=f"/store/{s['store_id']}", className="b wide"),
        ], className="sec"))
    return cards


@callback(Output("prefs", "data", allow_duplicate=True),
          Input({"type": "fav", "store": ALL}, "n_clicks"), State("prefs", "data"), prevent_initial_call=True)
def toggle_favorite(_clicks, prefs):
    """全站共用：任何頁面上的收藏按鈕。"""
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    m = merged(prefs)
    sid = ctx.triggered_id["store"]
    favs = list(m.get("favorites") or [])
    favs = [x for x in favs if x != sid] if sid in favs else favs + [sid]
    return {**m, "favorites": favs}
