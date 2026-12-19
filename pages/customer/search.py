"""⑮ 搜尋（C06）：依餐點或店名搜尋，仍套用過敏原、預算與飲食目標的過濾。"""
from dataclasses import replace

import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import ui
from components.state import location_of, merged, to_prefs
from pages.customer.favorites import store_summary
from services import catalog as cat
from services.filtering import list_dishes

dash.register_page(__name__, path="/search", title="快行食客｜搜尋")

MAX_RECENT = 5


def layout(q=None, **_):
    return html.Div([
        html.Div([
            ui.back_button("/"),
            dcc.Input(id="sr-q", value=q or "", placeholder="搜尋餐點或店名", className="f input grow",
                      debounce=True, autoFocus=True, type="search"),
            html.Button("✕", id="sr-clear", className="b sq", n_clicks=0, **{"aria-label": "清除搜尋"}),
        ], className="h"),
        html.Div(id="sr-body", className="bd"),
    ])


def _note(p):
    parts = []
    if p.allergens:
        parts.append("排除" + "、".join(cat.ALLERGEN_LABEL[a] for a in p.allergens))
    if p.goal != "不限":
        parts.append(f"目標：{p.goal}")
    parts.append(f"預算 ≤{p.budget}")
    return "已依你的設定" + "、".join(parts) + "（依標註結果過濾）"


def _recent(m):
    recent = m.get("recent_searches") or []
    if not recent:
        return None
    return html.Div([html.B("最近搜尋"),
                     html.Div([html.Button(t, id={"type": "sr-recent", "i": i}, className="c", n_clicks=0)
                               for i, t in enumerate(recent)], className="chips")], className="stack")


@callback(Output("sr-body", "children"), Input("sr-q", "value"), Input("prefs", "data"))
def render(q, prefs):
    m, p, loc = merged(prefs), to_prefs(prefs), location_of(prefs)
    q = (q or "").strip()
    if not q:
        return [html.Div("輸入餐點名稱（例如「雞胸」）或店名。", className="m"), _recent(m)]
    ql = q.lower()
    shown = [d for d in list_dishes(p, loc).items if ql in d["name"].lower() or ql in d["store_name"].lower()]
    every = list_dishes(replace(p, budget=10 ** 6, allergens=(), strict=False, show_unlabeled=True,
                                goal="不限", favorites_only=False), loc).items
    hidden = sum(1 for d in every if ql in d["name"].lower() or ql in d["store_name"].lower()) - len(shown)
    stores = [s for s in cat.list_stores() if ql in s["name"].lower() and not s.get("suspended")
              and (s["is_demo"] or p.include_real)]
    favs = m.get("favorites") or []
    dish_rows = []
    for d in shown:
        meta = f"{ui.price(d['price_twd'])}"
        if d["has_nutrition"]:
            meta += f"・蛋白質 {ui.fmt_num(d['protein_g'], 'g')}・{ui.fmt_num(d['kcal'])} kcal"
        else:
            meta += "・營養未標示"
        dish_rows.append(html.Div([
            dcc.Link(ui.dish_image(d, cls="thumb"), href=f"/dish/{d['dish_id']}"),
            html.Div([
                dcc.Link([html.B(d["name"]), html.Div(meta, className="m"),
                          html.Div([ui.badge(k, t) for k, t in d["badges"]] + ui.data_tags(d), className="tags")],
                         href=f"/dish/{d['dish_id']}", className="stack tight-stack"),
                ui.store_chip(d),   # 店名標籤放在名稱下方，避免跟文字搶寬度
            ], className="grow stack tight-stack"),
        ], className="alt-row sr-row"))
    store_rows = []
    for s in stores:
        info = store_summary(s, prefs)
        sub = ui.rating_text(s["rating"]) + (f"・步行 {info['walk']} 分" if info["walk"] is not None else "")
        store_rows.append(html.Div([
            dcc.Link([html.B(s["name"]), html.Div(sub, className="m")], href=f"/store/{s['store_id']}", className="grow"),
            ui.fav_button(s["store_id"], favs),
        ], className="alt-row sr-row"))
    return [
        html.Div(_note(p), className="m ok"),
        html.B(f"餐點 ({len(shown)})"),
        *(dish_rows or [html.Div("沒有符合條件的餐點。", className="m")]),
        html.Div(f"另有 {hidden} 份名稱符合，但因你的過敏原、預算或目標條件未顯示。", className="m") if hidden > 0 else None,
        html.B(f"店家 ({len(stores)})"),
        *(store_rows or [html.Div("沒有符合的店家。", className="m")]),
        html.Div([html.B("沒有想找的？"),
                  html.Button("回報缺少的餐點或店家", className="b dis", disabled=True, title="尚未開放")],
                 className="sec"),
        _recent(m),
    ]


@callback(Output("prefs", "data", allow_duplicate=True), Input("sr-q", "value"), State("prefs", "data"),
          prevent_initial_call=True)
def remember(q, prefs):
    """記住最近搜尋（只存在使用者的瀏覽器；登入時同步到帳號）。"""
    q = (q or "").strip()
    if not q:
        return no_update
    m = merged(prefs)
    recent = [q] + [t for t in (m.get("recent_searches") or []) if t != q]
    if recent[:MAX_RECENT] == (m.get("recent_searches") or [])[:MAX_RECENT]:
        return no_update
    return {**m, "recent_searches": recent[:MAX_RECENT]}


@callback(Output("sr-q", "value"), Input("sr-clear", "n_clicks"), Input({"type": "sr-recent", "i": ALL}, "n_clicks"),
          State("prefs", "data"), prevent_initial_call=True)
def set_query(_clear, _recent_clicks, prefs):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    if ctx.triggered_id == "sr-clear":
        return ""
    recent = merged(prefs).get("recent_searches") or []
    i = ctx.triggered_id["i"]
    return recent[i] if i < len(recent) else no_update
