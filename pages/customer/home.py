"""③ 首頁：餐點列表（C01–C04）＋⑩ 調整篩選、⑯ 排序、⑨ 切換地點 面板，③b 空狀態。"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import location_of, merged, to_prefs
from services import catalog as cat
from services.filtering import (ALL_CLOSED, NO_ALLERGEN_SAFE, NO_BUDGET_MATCH, NO_GOAL_MATCH, NO_NEARBY,
                                Prefs, count_with, list_dishes)
from services.locations import LOCATIONS
from services.ranking import SORTS

dash.register_page(__name__, path="/", title="快行食客｜首頁")

BUDGETS = [150, 200, 250, 300]


def _filter_sheet():
    body = [
        html.Div([html.B("我的過敏原（可複選）"),
                  ui.chips("f-allergens", ui.ALLERGEN_OPTIONS, [], multi=True)], className="sec"),
        html.Div([html.B("預算（單份上限）"),
                  ui.chips("f-budget", [{"label": str(b), "value": b} for b in BUDGETS] +
                           [{"label": "自訂", "value": "custom"}], 200),
                  dcc.Input(id="f-budget-custom", type="number", min=50, max=2000, step=10,
                            placeholder="輸入金額", className="f input hidden")], className="sec"),
        html.Div([html.B("飲食目標"),
                  ui.segmented("f-goal", ["減脂", "增肌", "不限"], "不限"),
                  html.Div("減脂：每餐熱量 ≤ 上限，依「蛋白質÷熱量」排序。增肌：蛋白質 ≥ 25 g，依蛋白質排序。"
                           "不限：不用營養篩選。飲食目標只影響篩選與排序，不是醫療建議。", className="m"),
                  html.Div([html.Span("每餐熱量上限"),
                            dcc.Dropdown(id="f-kcal", options=[500, 600, 700, 800], value=600,
                                         clearable=False, searchable=False, className="kcal-dd"),
                            html.Span("kcal")], className="f")], className="sec"),
        html.Div([
            ui.switch("f-strict", "過敏原嚴格模式", "開啟時，過敏原未確認的餐點不顯示", False),
            ui.switch("f-unlabeled", "顯示營養未標示的餐點",
                      "選了飲食目標時預設隱藏。開啟後會顯示「營養未標示」的餐點，請自行判斷", False),
            ui.switch("f-real", "顯示真實店家（僅供參考）",
                      "真實店家多半沒有營養與過敏原標示，也還不能線上預訂，只供對照", False),
        ], className="sec"),
    ]
    footer = html.Div([html.Button("重設", id="f-reset", className="b", n_clicks=0),
                       html.Button("套用", id="f-apply", className="b a", n_clicks=0)], className="cta flat")
    return ui.sheet("filter-sheet", "調整篩選", body, footer)


def _sort_sheet():
    return ui.sheet("sort-sheet", "排序", [
        dcc.RadioItems(id="s-sort", options=list(SORTS), value="推薦", className="list-radio",
                       labelClassName="f"),
        html.Div("「推薦」依飲食目標排序；其他排序不受目標影響，但仍套用你的過敏原與預算條件。", className="m"),
    ])


def _loc_sheet():
    return ui.sheet("loc-sheet", "切換地點", [
        html.Div("常用外勤地點", className="m"),
        dcc.RadioItems(id="l-loc", options=[{"label": l["name"], "value": l["id"]} for l in LOCATIONS],
                       value=LOCATIONS[0]["id"], className="list-radio", labelClassName="f"),
        html.Div("切換後，首頁餐點與步行時間會依新地點重新計算。示範地點座標為概略位置。", className="m"),
    ])


layout = html.Div([
    html.Div([
        html.Div([html.Div("目前位置", className="m"), html.B(id="h-loc")]),
        html.Button("切換", id="open-loc", className="b", n_clicks=0),
    ], className="h"),
    html.Div(id="onboard-banner"),
    html.Div([
        html.Button(id="chip-allergen", className="c", n_clicks=0),
        html.Button(id="chip-budget", className="c", n_clicks=0),
        html.Button(id="chip-goal", className="c", n_clicks=0),
    ], className="chip-row"),
    html.Div([html.Div(id="h-count", className="m"),
              html.Button(id="open-sort", className="c", n_clicks=0)], className="r pad"),
    html.Div(id="h-list", className="bd"),
    _filter_sheet(), _sort_sheet(), _loc_sheet(),
])


# ---------- 列表 ----------
def _chip_texts(p: Prefs):
    allergens = "、".join(cat.ALLERGEN_LABEL[a] for a in p.allergens) or "未設定"
    return (f"排除：{allergens} ▽", f"預算 ≤{p.budget} ▽", f"目標：{p.goal} ▽")


def _empty_state(p: Prefs, loc: dict, reason: str):
    msg = {
        NO_NEARBY: f"目前條件下，{loc['name']} {p.radius_m / 1000:g} 公里內沒有餐點",
        ALL_CLOSED: "附近的店家目前暫停接單，或餐點已售完",
        NO_BUDGET_MATCH: f"預算 {p.budget} 元內沒有符合條件的餐點",
        NO_ALLERGEN_SAFE: "依標註結果過濾後，沒有符合過敏原條件的餐點",
        NO_GOAL_MATCH: "沒有符合飲食目標的餐點（或營養未標示的餐點已隱藏）",
    }[reason]
    actions = []
    next_budget = next((b for b in BUDGETS if b > p.budget), None)
    if next_budget:
        extra = count_with(p, loc, budget=next_budget)
        if extra:
            actions.append(html.Button(f"放寬預算到 NT${next_budget}（多出 {extra} 份）",
                                       id={"type": "relax", "what": "budget", "value": next_budget},
                                       className="b a wide", n_clicks=0))
    if p.strict:
        extra = count_with(p, loc, strict=False)
        if extra:
            actions.append(html.Button(f"關閉嚴格模式（多出 {extra} 份，會顯示「未確認」警示）",
                                       id={"type": "relax", "what": "strict", "value": 0},
                                       className="b wide", n_clicks=0))
    if p.goal != "不限" and not p.show_unlabeled:
        extra = count_with(p, loc, show_unlabeled=True)
        if extra:
            actions.append(html.Button(f"顯示營養未標示的餐點（多出 {extra} 份）",
                                       id={"type": "relax", "what": "unlabeled", "value": 1},
                                       className="b wide", n_clicks=0))
    return html.Div([
        html.Div("插圖", className="i", style={"width": "120px", "height": "120px"}),
        html.B("沒有符合條件的餐點", style={"fontSize": "18px"}),
        html.Div(msg, className="m"),
        *actions,
        html.Button("切換地點", id="empty-loc", className="b wide", n_clicks=0),
        html.Div("我們不會自動修改你的設定", className="m"),
    ], className="empty")


@callback(
    Output("h-loc", "children"), Output("chip-allergen", "children"), Output("chip-budget", "children"),
    Output("chip-goal", "children"), Output("chip-goal", "className"), Output("open-sort", "children"),
    Output("h-count", "children"), Output("h-list", "children"), Output("onboard-banner", "children"),
    Input("prefs", "data"),
)
def render(prefs):
    p, loc = to_prefs(prefs), location_of(prefs)
    r = list_dishes(p, loc)
    chip_a, chip_b, chip_g = _chip_texts(p)
    banner = None
    if not merged(prefs)["onboarded"]:
        banner = html.Div([html.Span("還沒設定過敏原與預算？"),
                           dcc.Link("先完成設定 ›", href="/settings", className="b a")], className="banner")
    count = [f"{len(r.items)} 份餐點符合條件（依標註結果過濾）", html.Br(),
             f"已隱藏 {r.hidden_unconfirmed} 份（過敏原或營養未確認）"]
    if not r.items:
        body = _empty_state(p, loc, r.reason)
    else:
        first, rest = r.items[0], r.items[1:]
        body = [ui.dish_card(first, big=True), html.Div([ui.dish_card(d) for d in rest], className="grid2"),
                html.Div(ui.SAFETY_NOTE, className="m")]
    goal_cls = "c on" if p.goal != "不限" else "c"
    return (loc["name"], chip_a, chip_b, chip_g, goal_cls, f"排序：{p.sort} ▽", count, body, banner)


# ---------- 面板開關 ----------
def _toggle(opener_ids, sheet_id, extra_close=()):
    @callback(Output(sheet_id, "className", allow_duplicate=True),
              *[Input(i, "n_clicks") for i in opener_ids],
              Input(f"{sheet_id}-close", "n_clicks"), Input(f"{sheet_id}-backdrop", "n_clicks"),
              *[Input(i, "n_clicks") for i in extra_close],
              prevent_initial_call=True)
    def _t(*_):
        if not ctx.triggered or not ctx.triggered[0]["value"]:
            return no_update
        return "sheet open" if ctx.triggered_id in opener_ids else "sheet"
    return _t


_toggle(["chip-allergen", "chip-budget", "chip-goal"], "filter-sheet", extra_close=["f-apply"])
_toggle(["open-sort"], "sort-sheet")
_toggle(["open-loc", "empty-loc"], "loc-sheet")


# ---------- 篩選面板 ----------
@callback(
    Output("f-allergens", "value"), Output("f-budget", "value"), Output("f-budget-custom", "value"),
    Output("f-goal", "value"), Output("f-kcal", "value"), Output("f-strict", "value"),
    Output("f-unlabeled", "value"), Output("f-real", "value"),
    Input("chip-allergen", "n_clicks"), Input("chip-budget", "n_clicks"), Input("chip-goal", "n_clicks"),
    Input("f-reset", "n_clicks"),
    State("prefs", "data"),
)
def load_filter(_a, _b, _g, _reset, prefs):
    """打開面板時帶入目前設定；按「重設」回到目前已儲存的設定（不會自動儲存）。"""
    m = merged(prefs)
    budget = m["budget"] if m["budget"] in BUDGETS else "custom"
    custom = None if budget != "custom" else m["budget"]
    return (m["allergens"], budget, custom, m["goal"], m["kcal_cap"],
            ["on"] if m["strict"] else [], ["on"] if m["show_unlabeled"] else [],
            ["on"] if m["include_real"] else [])


def _draft(allergens, budget, custom, goal, kcal, strict, unlabeled, real):
    if budget == "custom":
        budget = int(custom) if custom else 200
    return {"allergens": allergens or [], "budget": int(budget), "goal": goal, "kcal_cap": int(kcal),
            "strict": bool(strict), "show_unlabeled": bool(unlabeled), "include_real": bool(real)}


FILTER_INPUTS = [Input("f-allergens", "value"), Input("f-budget", "value"), Input("f-budget-custom", "value"),
                 Input("f-goal", "value"), Input("f-kcal", "value"), Input("f-strict", "value"),
                 Input("f-unlabeled", "value"), Input("f-real", "value")]


@callback(Output("f-apply", "children"), Output("f-budget-custom", "className"),
          *FILTER_INPUTS, State("prefs", "data"))
def preview_count(*args):
    *vals, prefs = args
    draft = {**merged(prefs), **_draft(*vals)}
    n = len(list_dishes(to_prefs(draft), location_of(prefs)).items)
    return f"套用，顯示 {n} 份餐點", "f input" if vals[1] == "custom" else "f input hidden"


@callback(Output("prefs", "data", allow_duplicate=True), Input("f-apply", "n_clicks"),
          *[State(i.component_id, i.component_property) for i in FILTER_INPUTS], State("prefs", "data"),
          prevent_initial_call=True)
def apply_filter(n, *args):
    if not n:
        return no_update
    *vals, prefs = args
    return {**merged(prefs), **_draft(*vals)}


# ---------- 排序、地點 ----------
@callback(Output("s-sort", "value"), Output("l-loc", "value"), Input("prefs", "data"))
def load_sort_loc(prefs):
    m = merged(prefs)
    return m["sort"], m["loc"]


@callback(Output("prefs", "data", allow_duplicate=True), Output("sort-sheet", "className", allow_duplicate=True),
          Input("s-sort", "value"), State("prefs", "data"), prevent_initial_call=True)
def set_sort(sort, prefs):
    m = merged(prefs)
    if sort == m["sort"]:
        return no_update, no_update
    return {**m, "sort": sort}, "sheet"


@callback(Output("prefs", "data", allow_duplicate=True), Output("loc-sheet", "className", allow_duplicate=True),
          Input("l-loc", "value"), State("prefs", "data"), prevent_initial_call=True)
def set_loc(loc, prefs):
    m = merged(prefs)
    if loc == m["loc"]:
        return no_update, no_update
    return {**m, "loc": loc}, "sheet"


# ---------- 空狀態：使用者按下才放寬 ----------
@callback(Output("prefs", "data", allow_duplicate=True),
          Input({"type": "relax", "what": ALL, "value": ALL}, "n_clicks"),
          State("prefs", "data"), prevent_initial_call=True)
def relax(clicks, prefs):
    if not ctx.triggered_id or not any(clicks):
        return no_update
    m, t = merged(prefs), ctx.triggered_id
    if t["what"] == "budget":
        return {**m, "budget": t["value"]}
    if t["what"] == "strict":
        return {**m, "strict": False}
    return {**m, "show_unlabeled": True}
