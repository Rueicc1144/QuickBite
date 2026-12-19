"""平台管理後台共用：登入狀態、側欄、上方列。每個頁面與回呼都要檢查管理員身分。"""
from __future__ import annotations

import flask
from dash import Input, Output, callback, dcc, html, no_update
from dash.exceptions import PreventUpdate

NAV = [("overview", "/admin", "平台總覽"), ("review", "/admin/review", "入駐審核"),
       ("partners", "/admin/partners", "合作店家"),
       ("reports", "/admin/reports", "標註回報"), ("audit", "/admin/audit", "操作紀錄")]


def current_admin() -> dict | None:
    try:
        acc = flask.session.get("admin")
    except RuntimeError:
        return None
    return acc if acc and acc.get("role") == "admin" else None


def require_admin() -> dict:
    acc = current_admin()
    if not acc:
        raise PreventUpdate
    return acc


def actor(acc: dict) -> str:
    return f"{acc['manager_name']}（{acc['email']}）"


def login_required():
    return html.Div(html.Div([html.B("請先登入平台管理後台", style={"fontSize": "18px"}),
                              dcc.Link("前往登入", href="/admin/login", className="b a")], className="pn narrow"),
                    className="center-page")


def shell(active: str, title, content, acc: dict, tools=None):
    side = [html.Div([html.Div("快行食客", className="lg-t"), html.Span("平台管理後台", className="lg-s")],
                     className="lg")]
    side += [dcc.Link(label, href=href, className="on" if key == active else "") for key, href, label in NAV]
    side += [html.Div(style={"flex": 1}), dcc.Link("回顧客端", href="/")]
    top = html.Div([
        html.Div([title, tools] if tools else [title], className="fl"),
        html.Div([html.Span(f"{acc['manager_name']}・審核員", className="tx"),
                  html.Button("登出", id="a-logout", className="b", n_clicks=0)], className="fl"),
    ], className="tb")
    return html.Div([
        dcc.Location(id="a-nav", refresh=True),
        html.Div(side, className="sb admin-sb"),
        html.Div([top, html.Div(content, className="ct")], className="mn"),
    ], className="w")


@callback(Output("a-nav", "href"), Input("a-logout", "n_clicks"), prevent_initial_call=True)
def _logout(n):
    if not n:
        return no_update
    flask.session.pop("admin", None)
    return "/admin/login"
