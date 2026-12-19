"""404：找不到頁面（J01）。Dash 會自動用 pages/not_found_404.py 當作找不到網址時的畫面。"""
import dash
from dash import dcc, html

dash.register_page(__name__, path="/404", title="快行食客｜找不到頁面")

layout = html.Div([
    html.Div([html.B("找不到頁面"), html.Span()], className="h"),
    html.Div([
        html.Div("404", className="i", style={"width": "120px", "height": "120px", "fontSize": "28px"}),
        html.B("這個頁面不存在或已移除", style={"fontSize": "18px"}),
        html.Div("可能是網址打錯，或連結已失效。", className="m"),
        dcc.Link("回首頁看餐點", href="/", className="b a wide"),
        dcc.Link("查看我的訂單", href="/orders", className="b wide"),
        html.Div(["店家請到 ", dcc.Link("店家後台", href="/merchant/login", className="linkish"),
                  "；平台管理員請到 ", dcc.Link("管理後台", href="/admin/login", className="linkish"), "。"],
                 className="m"),
    ], className="empty bd"),
])
