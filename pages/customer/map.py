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
        # dash-leaflet 只在建立圖釘時讀取 iconOptions，之後改 class 不會重畫；
        # 所以把選取狀態放進 id，狀態改變時會重新建立這顆圖釘，顏色才會更新
        id={"type": "pin", "store": store["store_id"], "on": int(selected)},
        zIndexOffset=1000 if selected else 0,   # 選中的圖釘不被旁邊的蓋住
        position=[store["lat"], store["lng"]],
        iconOptions={"html": f'<div class="{cls}">{ui.rating_text(store["rating"])}</div>',
                     "className": "pin-wrap", "iconSize": PIN_SIZE, "iconAnchor": [32, 18]},
        title=store["name"],
    )


def layout(store=None, **_):
    return html.Div([
        dcc.Store(id="map-selected", data=store),
        dcc.Store(id="map-tap", data=0),   # 每點一次大頭針 +1（點同一個也算），用來展開收起的面板
        html.Div([
            dl.Map(id="map", center=[22.6215, 120.3070], zoom=14, style={"height": "100%"}, children=[
                dl.TileLayer(url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
                             attribution="&copy; OpenStreetMap contributors"),
                dl.LayerGroup(id="map-pins"),
            ]),
            dcc.Link("‹ 返回", href="/", className="b map-back"),
        ], className="map-wrap"),
        # 店家資訊：可往下拉收起、往上拉展開的底部面板（拖拉邏輯在 assets/map_sheet.js）
        html.Div([
            html.Button(html.Span(className="grip"), id="map-sheet-handle", className="sheet-handle",
                        **{"aria-label": "收起或展開店家資訊", "aria-expanded": "true", "aria-controls": "map-panel"}),
            html.Div(id="map-panel", className="map-panel"),
        ], id="map-sheet", className="map-sheet"),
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
        tags.append(ui.tag("合作店家・可預訂", "gs") if store["is_partner"] else ui.tag("僅供參考", "ref"))
        panel = [
            html.Div([html.B(store["name"]), html.Span(sub, className="m")], className="r"),
            html.Div(tags, className="tags"),
            html.Div(f"符合你條件的餐點 {len(result.items)} 份", className="m"),
            html.Div(f"星等來源：{store['rating_source']}", className="m")
            if ui.is_num(store["rating"]) and not store["is_demo"] else None,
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
          Input({"type": "pin", "store": ALL, "on": ALL}, "n_clicks"),
          Input({"type": "nocoord", "store": ALL}, "n_clicks"),
          State("map-selected", "data"), prevent_initial_call=True)
def select(_pins, _nocoord, current):
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    sid = ctx.triggered_id["store"]
    return no_update if sid == current else sid


@callback(Output("map-tap", "data"),
          Input({"type": "pin", "store": ALL, "on": ALL}, "n_clicks"), Input({"type": "nocoord", "store": ALL}, "n_clicks"),
          State("map-tap", "data"), prevent_initial_call=True)
def count_tap(_pins, _nocoord, n):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    return (n or 0) + 1


@callback(Output("map-sheet", "className"), Input("map-tap", "data"), State("map-sheet", "className"),
          prevent_initial_call=True)
def expand_on_select(_tap, current):
    """點新的大頭針時自動展開面板。

    收起是瀏覽器端（map_sheet.js）直接改 class，Dash 不知道；所以這裡每次交替回傳兩個不同的值，
    確保畫面一定會重新套用、拿掉「collapsed」。
    """
    return "map-sheet sel-b" if current == "map-sheet sel-a" else "map-sheet sel-a"
