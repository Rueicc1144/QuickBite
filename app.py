"""快行食客 QuickBite Go — Dash 啟動檔。

執行：venv\\Scripts\\python app.py，然後開 http://127.0.0.1:8050
"""
import os

import dash
from dash import Input, Output, dcc, html

from components.state import DEFAULT_PREFS

app = dash.Dash(
    __name__,
    use_pages=True,
    pages_folder="pages",
    suppress_callback_exceptions=True,
    title="快行食客 QuickBite Go",
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server

NAV = [("/", "首頁"), ("/orders", "訂單"), ("/me", "我的設定")]

app.layout = html.Div([
    dcc.Location(id="url"),
    # 使用者偏好存在瀏覽器（localStorage），重新整理後仍保留
    dcc.Store(id="prefs", storage_type="local", data=DEFAULT_PREFS),
    html.Div(dash.page_container, id="screen"),
    html.Nav([dcc.Link(label, href=href, id=f"nav-{i}", className="") for i, (href, label) in enumerate(NAV)],
             id="bottom-nav", className="v"),
], id="shell")


@app.callback(
    Output("shell", "className"),
    *[Output(f"nav-{i}", "className") for i in range(len(NAV))],
    Input("url", "pathname"),
)
def _nav(path):
    path = path or "/"
    if path.startswith("/merchant"):
        return ("wide", *[""] * len(NAV))
    section = "/orders" if path.startswith(("/orders", "/order/")) else \
        "/me" if path.startswith(("/me", "/settings")) else "/"
    return ("phone", *["on" if href == section else "" for href, _ in NAV])


if __name__ == "__main__":
    app.run(debug=os.environ.get("QB_DEBUG", "1") == "1")
