"""A2 審核申請詳情：店家資料、定位核對、證明文件、檢查表、審核決定。"""
import dash
from dash import Input, Output, State, callback, ctx, dcc, html, no_update

from components import admin_ui as aui
from components import ui
from components.state import ADMIN
from services.admin import CHECKLIST
from services.orders import OrderError

dash.register_page(__name__, path_template="/admin/application/<app_id>", title="快行食客｜審核申請")


def _row(label, value, extra=None):
    return html.Div([html.Span(label, className="tx kv-k"), html.Span([value, extra])], className="r kv")


def layout(app_id=None, **_):
    acc = aui.current_admin()
    if not acc:
        return aui.login_required()
    a = ADMIN.get_application(app_id)
    back = dcc.Link("‹ 回審核列表", href="/admin/review", className="b")
    if a is None:
        return aui.shell("review", html.B("審核申請"), html.Div("找不到這筆申請。", className="pn"), acc, back)
    f = a["data"]
    taxid_ok = f["tax_id"].isdigit() and len(f["tax_id"]) == 8
    decided = a["status"] in ("approved", "rejected")
    decision = html.Div([
        html.B("審核決定"),
        html.Label("備註／退回或補件原因（會顯示給店家）", htmlFor="ad-note", className="tx"),
        dcc.Textarea(id="ad-note", value=a["note"], className="f input area"),
        html.Div(id="ad-msg"),
        html.Div([html.Button("通過並開通後台", id="ad-approve", className="b a", n_clicks=0, disabled=decided),
                  html.Button("要求補件", id="ad-docs", className="b", n_clicks=0, disabled=decided),
                  html.Button("退回申請", id="ad-reject", className="b", n_clicks=0, disabled=decided)],
                 className="fl"),
        html.Div("通過後系統產生開通連結（示範版不寄信，店家在申請進度頁可看到）；所有決定會寫入操作紀錄。",
                 className="tx"),
    ], className="pn")
    if decided:
        decision.children.insert(1, html.Div(f"這筆申請已{a['status_label']}（{(a.get('decided_at') or '')[:16].replace('T', ' ')}）。",
                                             className="toast slim"))
    return aui.shell("review", html.B(f"審核申請　{a['app_id']}", className="tb-title"), [
        dcc.Store(id="ad-id", data=app_id),
        html.Div([ui.tag(a["status_label"], "g")], className="tags"),
        html.Div([
            html.Div([
                html.B("店家資料"),
                _row("店名", f["name"]),
                _row("統一編號", f["tax_id"], html.Span("　✓ 格式正確" if taxid_ok else "　⚠ 格式錯誤",
                                                    className="ok" if taxid_ok else "warn")),
                _row("負責人", f["owner"]),
                _row("地址", f["address"]),
                _row("聯絡", f"{f['phone']}・{f['email']}"),
                _row("店家類型", f["kind"]),
                _row("菜單提供方式", f.get("menu_mode") or "—"),
                _row("申請日", a["created_at"][:16].replace("T", " ")),
            ], className="pn"),
            html.Div([
                html.B("地圖定位核對"),
                html.Div("示範版未串接地理編碼：請依申請地址人工核對位置。開通後店家座標為「待補」，"
                         "補上之前顧客端不會顯示步行時間。", className="tx"),
                html.Div(f"申請地址：{f['address']}", className="i map-ph"),
                html.Div("定位偏差超過 50 公尺請退回補件【假設】", className="tx"),
                html.B("證明文件"),
                html.Div([html.Span("營業登記證明"), html.Span(f.get("license_file") or "未上傳", className="tx")],
                         className="r"),
                html.Div([html.Span("店面照片"), html.Span(f.get("photo_file") or "未上傳", className="tx")],
                         className="r"),
                html.Div("示範版只記錄檔名，無法預覽檔案內容。", className="tx"),
            ], className="pn"),
        ], className="g11"),
        html.Div([
            html.B("審核檢查表"),
            dcc.Checklist(id="ad-check", options=CHECKLIST, value=CHECKLIST if a["status"] == "approved" else [],
                          className="ack stack"),
            html.Div("4 項都勾選才能通過。", className="tx"),
        ], className="pn"),
        decision,
    ], acc, back)


@callback(Output("ad-msg", "children"),
          Input("ad-approve", "n_clicks"), Input("ad-docs", "n_clicks"), Input("ad-reject", "n_clicks"),
          State("ad-id", "data"), State("ad-check", "value"), State("ad-note", "value"),
          prevent_initial_call=True)
def decide(_a, _d, _r, app_id, checks, note):
    acc = aui.require_admin()
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    who = aui.actor(acc)
    try:
        if ctx.triggered_id == "ad-approve":
            r = ADMIN.approve(app_id, who, checks, note)
            return html.Div([html.B(f"✓ 已通過，開通店家 {r['store_id']}。"),
                             html.Div("店家可在申請進度頁取得開通連結並設定密碼。", className="tx")], className="toast")
        if ctx.triggered_id == "ad-docs":
            ADMIN.request_docs(app_id, who, note)
            return html.Div("已要求補件，原因會顯示在店家的申請進度頁。", className="toast")
        ADMIN.reject(app_id, who, note)
        return html.Div("已退回申請，原因會顯示在店家的申請進度頁。", className="toast")
    except OrderError as e:
        return html.Div(f"⚠ {e.message}", className="alert slim")
