"""A4 過敏原標註回報。優先處理「含有」與「不含」被質疑的項目；寧可少顯示也不誤導過敏的顧客。"""
import dash
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update

from components import admin_ui as aui
from components import ui
from components.state import ADMIN
from services import catalog as cat
from services.admin import REPORT_STATUS_LABEL
from services.orders import OrderError

dash.register_page(__name__, path="/admin/reports", title="快行食客｜標註回報")


def layout(**_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    return aui.shell("reports", html.B("過敏原標註回報", className="tb-title"), [
        dcc.Store(id="rp-selected"),
        html.Div("顧客回報「過敏原標註有誤或不確定」，優先處理「含有」與「不含」被質疑的項目。", className="tx"),
        dcc.RadioItems(id="rp-tab", value="open", className="s tabs", inline=True, labelClassName="seg"),
        html.Div(id="rp-msg"),
        html.Div(id="rp-table"),
        html.Div(id="rp-panel"),
    ], acc)


@callback(Output("rp-tab", "options"), Output("rp-table", "children"),
          Input("rp-tab", "value"), Input("rp-msg", "children"))
def render(tab, _msg):
    aui.require_admin()
    counts = ADMIN.report_counts()
    options = [{"label": f"{label} ({counts[k]})", "value": k} for k, label in REPORT_STATUS_LABEL.items()]
    groups = ADMIN.report_groups(tab)
    if not groups:
        return options, html.Div("目前沒有回報。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("店家", "餐點", "被質疑的過敏原", "回報數", "狀態", "")])
    body = [html.Tr([
        html.Td(g["store_name"]), html.Td(html.B(g["dish_name"])),
        html.Td(f"{g['allergen_label']}（標註：{g['labeled_state']}）"),
        html.Td(f"{g['count']} 則"), html.Td(ui.tag(REPORT_STATUS_LABEL[g["status"]], "g")),
        html.Td(html.Button("處理" if tab == "open" else "查看",
                            id={"type": "rp-open", "key": f"{g['dish_id']}|{g['allergen']}"},
                            className="b a sm" if tab == "open" else "b sm", n_clicks=0)),
    ]) for g in groups]
    return options, html.Table([html.Thead(head), html.Tbody(body)], className="t")


@callback(Output("rp-selected", "data"), Input({"type": "rp-open", "key": ALL}, "n_clicks"),
          State("rp-tab", "value"), prevent_initial_call=True)
def select(_, tab):
    aui.require_admin()
    if not ctx.triggered_id or not ctx.triggered[0]["value"]:
        return no_update
    return {"key": ctx.triggered_id["key"], "tab": tab}


@callback(Output("rp-panel", "children"), Input("rp-selected", "data"), Input("rp-msg", "children"))
def panel(sel, _msg):
    aui.require_admin()
    if not sel:
        return None
    dish_id, allergen = sel["key"].split("|")
    g = next((x for x in ADMIN.report_groups(sel["tab"]) if x["dish_id"] == dish_id and x["allergen"] == allergen), None)
    if g is None:
        return html.Div("這筆回報已處理完畢。", className="tx")
    descs = [html.Li(t) for t in g["descriptions"]] or [html.Li("（顧客未填寫說明）")]
    actions = None
    if g["status"] == "open":
        correct_opts = [cat.FREE, cat.CONTAINS, cat.UNKNOWN] if allergen != "cross_contact" else None
        actions = html.Div([
            html.Button("改為「未確認」並通知店家複核", id="rp-downgrade", className="b a", n_clicks=0),
            html.Button("確認標註無誤，結案", id="rp-dismiss", className="b", n_clicks=0),
            html.Div([dcc.Dropdown(id="rp-new", options=correct_opts or [], placeholder="更正為…",
                                   className="reason-dd", disabled=correct_opts is None),
                      html.Button("更正標註", id="rp-correct", className="b", n_clicks=0)], className="fl"),
        ], className="fl wrap")
    else:
        actions = html.Div([html.Button(id="rp-downgrade", className="hidden", n_clicks=0),
                            html.Button(id="rp-dismiss", className="hidden", n_clicks=0),
                            dcc.Dropdown(id="rp-new", className="hidden"),
                            html.Button(id="rp-correct", className="hidden", n_clicks=0)])
    return html.Div([
        html.B(f"處理　{g['dish_name']}（{g['store_name']}）"),
        html.Div([html.Span("目前標註", className="tx"),
                  html.B(f"{g['allergen_label']}：{g['current_state']}"), html.Span(f"來源：{g['source']}", className="tx")],
                 className="fl"),
        html.Div([html.Span("顧客說明（匿名）", className="tx"), html.Ul(descs)]),
        actions,
        html.Div("有人回報就先改成「未確認」並隱藏，寧可少顯示也不誤導過敏的顧客。", className="tx"),
    ], className="pn")


@callback(Output("rp-msg", "children"),
          Input("rp-downgrade", "n_clicks"), Input("rp-dismiss", "n_clicks"), Input("rp-correct", "n_clicks"),
          State("rp-selected", "data"), State("rp-new", "value"), prevent_initial_call=True)
def act(_d, _x, _c, sel, new_state):
    acc = aui.require_admin()
    if not ctx.triggered or not ctx.triggered[0]["value"] or not sel:
        return no_update
    dish_id, allergen = sel["key"].split("|")
    action = {"rp-downgrade": "downgrade", "rp-dismiss": "dismiss", "rp-correct": "correct"}[ctx.triggered_id]
    try:
        ADMIN.handle_report(dish_id, allergen, action, aui.actor(acc), new_state)
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert slim")
    msg = {"downgrade": "已改為「未確認」並通知店家複核；顧客端嚴格模式不再推薦這道餐點。",
           "dismiss": "已結案：標註維持不變。", "correct": f"已更正為「{new_state}」並結案。"}[action]
    return html.Div(msg, className="toast slim")
