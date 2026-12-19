"""⑪ 我的設定（B06）：設定摘要與資料說明。"""
import dash
from dash import Input, Output, callback, dcc, html

from components.state import DEMO_USER_NAME, location_of, merged
from services import catalog as cat

dash.register_page(__name__, path="/me", title="快行食客｜我的設定")


def _row(label, value, href="/settings"):
    return dcc.Link([html.Span(label), html.Span(f"{value} ›")], href=href, className="f row-link")


layout = html.Div([
    html.Div([html.B("我的設定"), html.Span()], className="h"),
    html.Div(id="me-body", className="bd"),
])


@callback(Output("me-body", "children"), Input("prefs", "data"))
def render(prefs):
    m = merged(prefs)
    allergens = "、".join(cat.ALLERGEN_LABEL[a] for a in m["allergens"]) or "未設定"
    return [
        html.Div([html.Div([html.B(DEMO_USER_NAME, style={"fontSize": "16px"}),
                            html.Div("示範帳號（尚未做登入）", className="m")])], className="sec"),
        html.Div([html.B("我的飲食"),
                  _row("過敏原", allergens),
                  _row("嚴格模式", "開" if m["strict"] else "關"),
                  _row("午餐預算", f"{m['budget']} 元"),
                  _row("飲食目標", m["goal"], href="/")], className="sec"),
        html.Div([html.B("常用地點"), _row("目前位置", location_of(prefs)["name"])], className="sec"),
        html.Div([
            html.B("關於資料"),
            html.Div("餐點與過敏原由團隊依店家公開菜單標註。過敏原分「不含／含有／未確認」三種："
                     "只有店家逐項標示才會是「不含」；沒有依據就是「未確認」。營養數字只抄店家公開標示，"
                     "沒有就標「營養未標示」，不估算。篩選結果是依標註結果過濾，嚴重過敏者請向店家再確認。",
                     className="m"),
            html.Div("標示「示範資料」的店家與餐點是虛構的，用來展示下單流程。", className="m"),
        ], className="sec"),
    ]
