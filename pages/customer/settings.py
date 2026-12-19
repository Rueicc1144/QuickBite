"""② 首次設定（B01–B05）：過敏原、嚴格模式、預算、目前位置。"""
import dash
from dash import Input, Output, State, callback, dcc, html, no_update

from components import ui
from components.state import merged
from services.locations import LOCATIONS

dash.register_page(__name__, path="/settings", title="快行食客｜我的設定")

BUDGETS = [150, 200, 250]

layout = html.Div([
    html.Div([html.B("我的設定"), html.Span("只需 3 項即可開始", className="m")], className="h"),
    html.Div([
        html.Div([
            html.B("過敏原（優先排除）"),
            ui.chips("st-allergens", ui.ALLERGEN_OPTIONS, [], multi=True),
            ui.switch("st-strict", "過敏原嚴格模式", "開啟時，過敏原未確認的餐點不推薦", False),
        ], className="sec"),
        html.Div([
            html.Div([html.B("午餐預算上限"), html.B(id="st-budget-label", style={"fontSize": "18px"})],
                     className="r"),
            ui.chips("st-budget", [{"label": str(b), "value": b} for b in BUDGETS] +
                     [{"label": "其他金額", "value": "custom"}], 200),
            dcc.Input(id="st-budget-custom", type="number", min=50, max=2000, step=10,
                      placeholder="輸入金額", className="f input hidden"),
            html.Div("之後可在首頁隨時調整", className="m"),
        ], className="sec"),
        html.Div([
            html.Div("目前位置", className="m"),
            dcc.RadioItems(id="st-loc", options=[{"label": l["name"], "value": l["id"]} for l in LOCATIONS],
                           value=LOCATIONS[0]["id"], className="list-radio", labelClassName="f"),
        ], className="sec"),
        html.Div(id="st-error", className="g"),
    ], className="bd"),
    html.Div(html.Button("儲存並開始推薦", id="st-save", className="b a", n_clicks=0), className="cta"),
    dcc.Location(id="st-redirect"),
])


@callback(Output("st-allergens", "value"), Output("st-strict", "value"), Output("st-budget", "value"),
          Output("st-budget-custom", "value"), Output("st-loc", "value"), Input("st-save", "id"),
          State("prefs", "data"))
def load(_, prefs):
    m = merged(prefs)
    budget = m["budget"] if m["budget"] in BUDGETS else "custom"
    return (m["allergens"], ["on"] if m["strict"] else [], budget,
            m["budget"] if budget == "custom" else None, m["loc"])


@callback(Output("st-budget-label", "children"), Output("st-budget-custom", "className"),
          Input("st-budget", "value"), Input("st-budget-custom", "value"))
def budget_label(budget, custom):
    if budget == "custom":
        return (f"NT$ {int(custom)}" if custom else "NT$ —"), "f input"
    return f"NT$ {budget}", "f input hidden"


@callback(Output("prefs", "data", allow_duplicate=True), Output("st-redirect", "href"),
          Output("st-error", "children"),
          Input("st-save", "n_clicks"),
          State("st-allergens", "value"), State("st-strict", "value"), State("st-budget", "value"),
          State("st-budget-custom", "value"), State("st-loc", "value"), State("prefs", "data"),
          prevent_initial_call=True)
def save(n, allergens, strict, budget, custom, loc, prefs):
    if not n:
        return no_update, no_update, no_update
    if budget == "custom":
        if not custom or int(custom) < 50:
            return no_update, no_update, "請輸入 50 元以上的預算"
        budget = int(custom)
    return ({**merged(prefs), "onboarded": True, "allergens": allergens or [], "strict": bool(strict),
             "budget": int(budget), "loc": loc}, "/", None)
