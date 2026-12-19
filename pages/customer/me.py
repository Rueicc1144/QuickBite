"""⑪ 我的設定（B06）：設定摘要與資料說明。"""
import dash
import flask
from dash import ALL, Input, Output, callback, ctx, dcc, html, no_update

from components.state import DEFAULT_PREFS, current_user, location_of, merged
from services import catalog as cat

dash.register_page(__name__, path="/me", title="快行食客｜我的設定")


def _row(label, value, href="/settings"):
    return dcc.Link([html.Span(label), html.Span(f"{value} ›")], href=href, className="f row-link")


layout = html.Div([
    dcc.Location(id="me-go", refresh=True),
    html.Div([html.B("我的設定"), html.Span()], className="h"),
    html.Div(id="me-body", className="bd"),
])


@callback(Output("me-body", "children"), Input("prefs", "data"))
def render(prefs):
    m = merged(prefs)
    allergens = "、".join(cat.ALLERGEN_LABEL[a] for a in m["allergens"]) or "未設定"
    user = current_user()
    if user:
        account = html.Div([html.Div([html.B(user["name"], style={"fontSize": "16px"}),
                                      html.Div(user["email"], className="m")]),
                            html.Span("已登入", className="gs")], className="sec row-sec")
    else:
        account = html.Div([html.Div([html.B("訪客", style={"fontSize": "16px"}),
                                      html.Div("偏好只存在這台裝置；登入後會同步到帳號", className="m")]),
                            dcc.Link("登入或註冊", href="/login?next=/me", className="b a")], className="sec row-sec")
    favs = len(m.get("favorites") or [])
    tail = [html.Button("登出", id={"type": "me-logout", "n": 0}, className="b wide", n_clicks=0),
            html.Div("登出後會清除這台裝置上的過敏原與偏好設定，下次登入會從帳號載入。", className="m center")] if user else []
    return [
        account,
        html.Div([html.B("我的飲食"),
                  _row("過敏原", allergens),
                  _row("嚴格模式", "開" if m["strict"] else "關"),
                  _row("午餐預算", f"{m['budget']} 元"),
                  _row("飲食目標", m["goal"], href="/")], className="sec"),
        html.Div([html.B("我的收藏"), _row("收藏店家", f"{favs} 家", href="/favorites")], className="sec"),
        html.Div([html.B("常用地點"), _row("目前位置", location_of(prefs)["name"])], className="sec"),
        html.Div([
            html.B("關於資料"),
            html.Div("餐點與過敏原由團隊依店家公開菜單標註。過敏原分「不含／含有／未確認」三種："
                     "只有店家逐項標示才會是「不含」；沒有依據就是「未確認」。營養數字只抄店家公開標示，"
                     "沒有就標「營養未標示」，不估算。篩選結果是依標註結果過濾，嚴重過敏者請向店家再確認。",
                     className="m"),
            html.Div("標示「示範資料」的店家與餐點是虛構的，用來展示下單流程。", className="m"),
        ], className="sec"),
        *tail,
    ]


@callback(Output("me-go", "href"), Output("prefs", "data", allow_duplicate=True),
          Input({"type": "me-logout", "n": ALL}, "n_clicks"), prevent_initial_call=True)
def logout(_):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update, no_update
    flask.session.pop("customer", None)
    return "/", dict(DEFAULT_PREFS)   # 不把過敏原等個人偏好留在共用裝置上
