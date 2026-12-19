"""M4 餐點管理：列表、標註狀態、上下架。"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import merchant_ui as mui
from components import ui
from components.state import MERCHANT
from services import catalog as cat
from services.merchant import MerchantService
from services.orders import OrderError

dash.register_page(__name__, path="/merchant/menu", title="快行食客｜餐點管理")

TABS = [("all", "全部"), ("todo", "標註未完成"), ("off", "已下架")]


def layout(tab="all", **_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    return mui.shell("menu", html.B("餐點管理", className="tb-title"), [
        html.Div([
            dcc.Input(id="mm-search", placeholder="搜尋餐點", className="f input", debounce=True,
                      style={"width": "240px"}),
            dcc.RadioItems(id="mm-tab", value=tab if tab in dict(TABS) else "all", className="s tabs",
                           inline=True, labelClassName="seg"),
            html.Div(style={"flex": 1}),
            html.Button("匯入 CSV", className="b dis", disabled=True, title="尚未開放"),
            dcc.Link("＋ 新增餐點", href="/merchant/menu/new", className="b a"),
        ], className="fl wrap"),
        html.Div(id="mm-msg"),
        html.Div(id="mm-table"),
        html.Div("「未確認」的餐點，對設定了該過敏原的客人預設不顯示。店家確認後，來源會改為「店家確認」。",
                 className="tx"),
    ], acc)


def _status(d):
    n = MerchantService.unknown_count(d)
    if n:
        return html.Span(f"？ {n} 項未確認", className="warn")
    return html.Span("✓ 8 項已標註", className="ok")


@callback(Output("mm-tab", "options"), Output("mm-table", "children"),
          Input("mm-tab", "value"), Input("mm-search", "value"), Input("mm-msg", "children"))
def render(tab, q, _msg):
    store_id = mui.require_store()
    dishes = cat.store_dishes(store_id)
    groups = {"all": dishes, "todo": [d for d in dishes if MerchantService.unknown_count(d)],
              "off": [d for d in dishes if not d["available"]]}
    options = [{"label": f"{label} {len(groups[k])}", "value": k} for k, label in TABS]
    rows = [d for d in groups[tab] if not q or q.strip() in d["name"]]
    if not rows:
        return options, html.Div("沒有符合的餐點。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("圖", "餐點", "價格", "上架", "過敏原標註", "標註來源", "")])
    body = []
    for d in rows:
        state = []
        if d["sold_out"]:
            state.append(ui.tag("今日售完", "g"))
        body.append(html.Tr([
            html.Td(ui.dish_image(d, cls="thumb")),
            html.Td([html.B(d["name"]), html.Div(state, className="tags")]),
            html.Td(ui.price(d["price_twd"])),
            html.Td(html.Button("上架中" if d["available"] else "已下架",
                                id={"type": "mm-avail", "dish": d["dish_id"]}, n_clicks=0,
                                className="b sm on-btn" if d["available"] else "b sm",
                                title="點一下切換上架／下架")),
            html.Td(_status(d)),
            html.Td(html.Span(mui.annotation_source(d), className="tx")),
            html.Td(dcc.Link("編輯", href=f"/merchant/menu/{d['dish_id']}", className="b sm")),
        ]))
    return options, html.Table([html.Thead(head), html.Tbody(body)], className="t")


@callback(Output("mm-msg", "children"), Input({"type": "mm-avail", "dish": ALL}, "n_clicks"),
          prevent_initial_call=True)
def toggle(_clicks):
    store_id = mui.require_store()
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    dish_id = ctx.triggered_id["dish"]
    try:
        d = cat.get_dish(dish_id)
        MERCHANT.set_available(store_id, dish_id, not d["available"])
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert slim")
    return html.Div(f"{d['name']}：已{'下架' if d['available'] else '上架'}", className="toast slim")
