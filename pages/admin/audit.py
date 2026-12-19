"""操作紀錄：所有審核、暫停、標註處理都會留下紀錄。"""
import dash
from dash import Input, Output, callback, dcc, html

from components import admin_ui as aui
from components.state import ADMIN

dash.register_page(__name__, path="/admin/audit", title="快行食客｜操作紀錄")


def layout(**_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    return aui.shell("audit", html.B("操作紀錄", className="tb-title"), [
        dcc.Interval(id="au-poll", interval=10000),
        html.Div(id="au-table"),
        html.Div("顯示最近 200 筆。紀錄只能新增，不能修改或刪除。", className="tx"),
    ], acc)


@callback(Output("au-table", "children"), Input("au-poll", "n_intervals"))
def render(_):
    aui.require_admin()
    logs = ADMIN.audit()
    if not logs:
        return html.Div("還沒有操作紀錄。", className="tx empty-row")
    head = html.Tr([html.Th(h) for h in ("時間", "操作者", "動作", "對象", "內容")])
    body = [html.Tr([html.Td(l["at"][:16].replace("T", " ")), html.Td(l["actor"]), html.Td(html.B(l["action"])),
                     html.Td(l["target"]), html.Td(l["detail"])]) for l in logs]
    return html.Table([html.Thead(head), html.Tbody(body)], className="t")
