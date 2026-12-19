"""M8 店家申請入駐表單（不需登入）。上傳的檔案在示範版只記錄檔名，不儲存內容。"""
import dash
import flask
from dash import Input, Output, State, callback, dcc, html, no_update

from components import ui
from components.state import MERCHANT
from services.merchant import STORE_KINDS
from services.orders import OrderError

dash.register_page(__name__, path="/merchant/apply", title="快行食客｜申請入駐")

STEPS = ["① 店家資料", "② 證明文件", "③ 菜單與授權", "④ 送出申請"]


def _field(fid, label, placeholder="", **kw):
    return html.Div([html.Label(label, htmlFor=fid, className="tx"),
                     dcc.Input(id=fid, placeholder=placeholder, className="f input", **kw)], className="fld")


def _upload(fid, label):
    return html.Div([html.Span(label), dcc.Upload(id=fid, children=html.Span("上傳檔案", className="b"),
                                                  accept=".pdf,.jpg,.jpeg,.png", max_size=5 * 1024 * 1024),
                     html.Span(id=f"{fid}-name", className="tx")], className="r")


layout = html.Div([
    dcc.Location(id="ap-go", refresh="callback-nav"),
    html.Div([html.B("快行食客 店家申請入駐", style={"fontSize": "18px"}),
              dcc.Link("已有帳號？登入", href="/merchant/login", className="b")], className="tb"),
    html.Div([
        html.Div([html.Div(s, className="on" if i == 0 else "") for i, s in enumerate(STEPS)], className="st4 wide-steps"),
        html.Div([
            html.B("① 店家資料"),
            html.Div([_field("ap-name", "店名"), _field("ap-taxid", "統一編號", "8 碼", maxLength=8, inputMode="numeric"),
                      _field("ap-owner", "負責人姓名"), _field("ap-phone", "聯絡電話", type="tel"),
                      _field("ap-email", "聯絡 Email（用來開通後台）", type="email"),
                      _field("ap-address", "店家地址")], className="g2c"),
            html.Div("地圖定位：審核時由平台依地址標出並與店家確認（示範版未開放拖曳校正）。", className="tx"),
            html.Div([html.Span("店家類型", className="tx"), ui.chips("ap-kind", STORE_KINDS, None)], className="fld"),
            html.Div("8 碼統編送出前自動檢查格式", className="tx"),
        ], className="pn"),
        html.Div([
            html.B("② 證明文件"),
            _upload("ap-license", "營業登記證明（必填）"),
            _upload("ap-photo", "店面照片（含招牌）"),
            html.Div("檔案僅供審核使用，審核完成後不對外顯示。支援 PDF／JPG／PNG，單檔 5 MB 內。"
                     "示範版只記錄檔名，不儲存檔案內容。", className="tx"),
        ], className="pn"),
        html.Div([
            html.B("③ 菜單與授權"),
            html.Div([html.Span("菜單提供方式", className="tx"),
                      ui.chips("ap-menu", ["我自己上傳／填寫", "請團隊先依公開菜單整理"], "我自己上傳／填寫")],
                     className="fld"),
            dcc.Checklist(id="ap-agree", options=[
                {"label": "我同意平台使用我提供的餐點資料顯示給顧客", "value": "agree_data"},
                {"label": "我了解過敏原標註由店家確認並負責，嚴重過敏者仍須現場再確認", "value": "agree_allergen"},
                {"label": "我同意合作條款與隱私權政策", "value": "agree_terms"},
            ], value=[], className="ack stack"),
        ], className="pn"),
        html.Div(id="ap-error"),
        html.Div([html.Span(style={"flex": 1}),
                  html.Button("④ 送出申請", id="ap-submit", className="b a", n_clicks=0)], className="fl"),
    ], className="ct narrow-ct"),
], className="apply-page")


for _fid in ("ap-license", "ap-photo"):
    @callback(Output(f"{_fid}-name", "children"), Input(_fid, "filename"), prevent_initial_call=True)
    def _show_name(name):
        return f"已選擇：{name}" if name else ""


@callback(Output("ap-go", "pathname"), Output("ap-error", "children"),
          Input("ap-submit", "n_clicks"),
          State("ap-name", "value"), State("ap-taxid", "value"), State("ap-owner", "value"),
          State("ap-phone", "value"), State("ap-email", "value"), State("ap-address", "value"),
          State("ap-kind", "value"), State("ap-license", "filename"), State("ap-photo", "filename"),
          State("ap-menu", "value"), State("ap-agree", "value"), prevent_initial_call=True)
def submit(n, name, taxid, owner, phone, email, address, kind, lic, photo, menu, agree):
    if not n:
        return no_update, no_update
    agree = agree or []
    form = {"name": name, "tax_id": taxid, "owner": owner, "phone": phone, "email": email, "address": address,
            "kind": kind, "license_file": lic, "photo_file": photo, "menu_mode": menu,
            "agree_data": "agree_data" in agree, "agree_allergen": "agree_allergen" in agree,
            "agree_terms": "agree_terms" in agree}
    try:
        app_id = MERCHANT.submit_application(form)
    except OrderError as e:
        return no_update, html.Div([html.B("請修正以下項目："),
                                    html.Ul([html.Li(x) for x in e.message.split("；")])], className="alert")
    # 申請編號與 Email 放 Session，不放網址，避免個資出現在網址列
    flask.session["last_application"] = {"app_id": app_id, "email": email.strip().lower()}
    return "/merchant/applied", None
