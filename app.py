"""快行食客 QuickBite Go — Dash 啟動檔。

執行：venv\\Scripts\\python app.py，然後開 http://127.0.0.1:8050
"""
import os
import secrets
from pathlib import Path


def _load_env(path=Path(__file__).with_name(".env")):
    """讀取 .env（金鑰不寫在程式裡，也不推上 GitHub）。"""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_env()

import dash  # noqa: E402
from dash import Input, Output, dcc, html  # noqa: E402

from components.state import CUSTOMERS, DEFAULT_PREFS, ORDERS, current_user_id  # noqa: E402

# 資料庫是空的時候產生過去 30 天的模擬歷史資料（services/seed.py）；QB_SEED=0 可關閉，展示全新狀態
if os.environ.get("QB_SEED", "1") != "0":
    from services.seed import seed_if_empty  # noqa: E402
    seed_if_empty(ORDERS.db_path)

app = dash.Dash(
    __name__,
    use_pages=True,
    pages_folder="pages",
    suppress_callback_exceptions=True,
    title="快行食客 QuickBite Go",
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server
# 店家後台登入用的 Session 金鑰；沒設定時每次啟動隨機產生（重啟後需重新登入）
server.secret_key = os.environ.get("QB_SECRET_KEY") or secrets.token_hex(32)

NAV = [("/", "首頁"), ("/orders", "訂單"), ("/me", "我的設定")]

app.layout = html.Div([
    dcc.Location(id="url"),
    # 使用者偏好存在瀏覽器（localStorage），重新整理後仍保留
    dcc.Store(id="prefs", storage_type="local", data=DEFAULT_PREFS),
    dcc.Store(id="prefs-synced"),   # 登入中時把偏好同步到帳號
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
    if path.startswith(("/merchant", "/admin")):
        return ("wide", *[""] * len(NAV))
    section = "/orders" if path.startswith(("/orders", "/order/", "/pay/")) else \
        "/me" if path.startswith(("/me", "/settings", "/favorites", "/login")) else "/"
    return ("phone", *["on" if href == section else "" for href, _ in NAV])


@app.callback(Output("prefs-synced", "data"), Input("prefs", "data"), prevent_initial_call=True)
def _sync_prefs(prefs):
    """登入中的顧客：偏好變更時存到帳號（訪客只存在瀏覽器）。"""
    uid = current_user_id()
    if uid and prefs:
        CUSTOMERS.save_prefs(uid, prefs)
        return uid
    return None


if __name__ == "__main__":
    app.run(debug=os.environ.get("QB_DEBUG", "1") == "1")
