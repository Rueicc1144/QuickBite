"""A1 入駐審核列表。先申請先審；超過 3 個工作天未處理標紅提醒。"""
import dash
from dash import Input, Output, callback, dcc, html

from components import admin_ui as aui
from components import merchant_ui as mui
from components import ui
from components.state import ADMIN
from services.admin import APP_STATUS_LABEL, OVERDUE_WORKDAYS

dash.register_page(__name__, path="/admin/review", title="快行食客｜入駐審核")

TABS = ["reviewing", "need_docs", "approved", "rejected"]


def layout(**_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    return aui.shell("review", html.B("入駐審核", className="tb-title"), [
        dcc.Interval(id="ar-poll", interval=10000),
        html.Div(id="ar-kpi", className="kp"),
        html.Div([dcc.RadioItems(id="ar-tab", value="reviewing", className="s tabs", inline=True, labelClassName="seg"),
                  html.Div(style={"flex": 1}),
                  dcc.Input(id="ar-q", placeholder="搜尋店名或統編", className="f input", debounce=True,
                            style={"width": "240px"})], className="fl wrap"),
        html.Div(id="ar-table"),
        html.Div(f"先申請先審；超過 {OVERDUE_WORKDAYS} 個工作天未處理會標紅提醒。", className="tx"),
    ], acc)


@callback(Output("ar-kpi", "children"), Output("ar-tab", "options"), Output("ar-table", "children"),
          Input("ar-poll", "n_intervals"), Input("ar-tab", "value"), Input("ar-q", "value"))
def render(_n, tab, q):
    aui.require_admin()
    s = ADMIN.application_summary()
    kpis = [mui.kpi("待審核", str(s["reviewing"])), mui.kpi("待補件", str(s["need_docs"])),
            mui.kpi("本月已通過", str(s["approved_month"])),
            mui.kpi("平均審核時間", f"{s['avg_days']} 天" if s["avg_days"] is not None else "—")]
    options = [{"label": f"{APP_STATUS_LABEL[t]} ({s['counts'][t]})", "value": t} for t in TABS]
    rows = ADMIN.list_applications(tab, q)
    if not rows:
        return kpis, options, html.Div("目前沒有申請。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("申請編號", "店名", "類型", "申請日", "狀態", "")])
    body = []
    for a in rows:
        action = "開始審核" if a["status"] == "reviewing" else "查看"
        status = [ui.tag(a["status_label"], "g")]
        if a["overdue"]:
            status.append(ui.tag(f"⚠ 超過 {OVERDUE_WORKDAYS} 個工作天", "overdue"))
        body.append(html.Tr([
            html.Td(html.B(a["app_id"])), html.Td(a["data"]["name"]), html.Td(a["data"]["kind"]),
            html.Td(a["created_at"][:10]), html.Td(html.Div(status, className="tags")),
            html.Td(dcc.Link(action, href=f"/admin/application/{a['app_id']}",
                             className="b a sm" if a["status"] == "reviewing" else "b sm")),
        ], className="overdue-row" if a["overdue"] else ""))
    return kpis, options, html.Table([html.Thead(head), html.Tbody(body)], className="t")
