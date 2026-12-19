"""④ 地圖：店家位置（C10）。大頭針顯示店家星等，所有大頭針大小一致。"""
from dataclasses import replace

import dash
import dash_leaflet as dl
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import location_of, to_prefs
from services import catalog as cat
from services.filtering import list_dishes
from services.walking import haversine_m, walking_minutes

dash.register_page(__name__, path="/map", title="快行食客｜地圖")

PIN_SIZE = [64, 36]  # 所有大頭針同一尺寸，不用大小表示好壞


def _pin(store, selected):
    cls = "pin on" if selected else "pin"
    return dl.DivMarker(
        id={"type": "pin", "store": store["store_id"]},
        position=[store["lat"], store["lng"]],
        iconOptions={"html": f'<div class="{cls}">{ui.rating_text(store["rating"])}</div>',
                     "className": "pin-wrap", "iconSize": PIN_SIZE, "iconAnchor": [32, 18]},
        title=store["name"],
    )


def layout(store=None, **_):
    return html.Div([
        dcc.Store(id="map-selected", data=store),
        html.Div([
            dl.Map(id="map", center=[22.6215, 120.3070], zoom=14, style={"height": "100%"}, children=[
                dl.TileLayer(url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
                             attribution="&copy; OpenStreetMap contributors"),
                dl.LayerGroup(id="map-pins"),
            ]),
            dcc.Link("‹ 返回", href="/", className="b map-back"),
        ], className="map-wrap"),
        html.Div(id="map-panel", className="map-panel"),
    ], className="map-page")


@callback(Output("map-pins", "children"), Output("map", "center"), Output("map-panel", "children"),
          Input("map-selected", "data"), Input("prefs", "data"))
def render(selected, prefs):
    loc = location_of(prefs)
    stores = [s for s in cat.list_stores() if not s.get("suspended")]   # 平台暫停合作的店家不顯示
    with_coords = [s for s in stores if ui.is_num(s["lat"]) and ui.is_num(s["lng"])]
    no_coords = [s for s in stores if s not in with_coords]
    pins = [_pin(s, s["store_id"] == selected) for s in with_coords]
    pins.append(dl.CircleMarker(center=[loc["lat"], loc["lng"]], radius=10, color="#fff", weight=3,
                                fillColor="#3F6358", fillOpacity=1,
                                children=dl.Tooltip("你在這裡", permanent=True, direction="bottom")))

    store = cat.get_store(selected) if selected else None
    center = [loc["lat"], loc["lng"]]
    if store is None:
        panel = [html.B("點大頭針查看店家"),
                 html.Div("星等標在大頭針上；所有大頭針大小相同。", className="m")]
    else:
        result = list_dishes(replace(to_prefs(prefs), include_real=True, favorites_only=False), loc,
                             df=cat.dishes_with_store().query("store_id == @selected"))
        has_coords = ui.is_num(store["lat"])
        if has_coords:
            center = [store["lat"], store["lng"]]
            walk = walking_minutes(haversine_m(loc["lat"], loc["lng"], store["lat"], store["lng"]))
            sub = f"{ui.rating_text(store['rating'])}・步行 {walk} 分"
        else:
            sub = f"{ui.rating_text(store['rating'])}・尚無座標，暫不顯示在地圖上"
        tags = []
        if store["is_demo"]:
            tags.append(ui.tag("示範資料", "demo"))
        tags.append(ui.tag("合作店家・可預訂", "gs") if store["is_partner"] else ui.tag("僅供參考", "ref"))
        panel = [
            html.Div([html.B(store["name"]), html.Span(sub, className="m")], className="r"),
            html.Div(tags, className="tags"),
            html.Div(f"符合你條件的餐點 {len(result.items)} 份", className="m"),
            html.Div(f"星等來源：{store['rating_source']}", className="m") if ui.is_num(store["rating"]) else None,
            dcc.Link("查看店家菜單", href=f"/store/{store['store_id']}", className="b a wide"),
        ]
    if no_coords:
        panel.append(html.Details([
            html.Summary(f"另有 {len(no_coords)} 家店尚未補座標，暫不顯示在地圖上", className="m"),
            html.Div([html.Button(f"{s['name']}　{ui.rating_text(s['rating'])}",
                                  id={"type": "nocoord", "store": s["store_id"]}, className="f row-link",
                                  n_clicks=0) for s in no_coords]),
        ]))
    return pins, center, panel


@callback(Output("map-selected", "data"),
          Input({"type": "pin", "store": ALL}, "n_clicks"),
          Input({"type": "nocoord", "store": ALL}, "n_clicks"),
          State("map-selected", "data"), prevent_initial_call=True)
def select(_pins, _nocoord, current):
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    sid = ctx.triggered_id["store"]
    return no_update if sid == current else sid
