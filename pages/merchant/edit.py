"""M5 編輯餐點與過敏原標註。沒有把握就選「未確認」，系統不會替店家猜測。"""
import dash
from dash import Input, Output, State, callback, dcc, html, no_update

from components import merchant_ui as mui
from components import ui
from components.state import ADMIN, MERCHANT
from services import catalog as cat
from services.merchant import MerchantService
from services.orders import OrderError

dash.register_page(__name__, path_template="/merchant/menu/<dish_id>", title="快行食客｜編輯餐點")

TRI = [cat.FREE, cat.CONTAINS, cat.UNKNOWN]


def _num_field(fid, label, value):
    return html.Div([html.Label(label, htmlFor=fid, className="tx"),
                     dcc.Input(id=fid, type="number", min=0, value=value, className="f input")], className="fld")


def layout(dish_id=None, **_):
    acc = mui.current_account()
    if not acc:
        return mui.login_required()
    is_new = dish_id == "new"
    d = None if is_new else cat.get_dish(dish_id)
    if not is_new and (d is None or d["store_id"] != acc["store_id"]):
        return mui.shell("menu", html.B("編輯餐點"), html.Div("找不到這道餐點，或不屬於你的店家。", className="pn"), acc)
    f = MerchantService.dish_fields(d) if d else {
        "name": "", "price_twd": None, "description": "", "available": True, "sold_out": False,
        "kcal": None, "protein_g": None, "fat_g": None, "carb_g": None, "cross_contact": "",
        **{f"allergen_{k}": cat.UNKNOWN for k in cat.ALLERGEN_KEYS}}
    source = mui.annotation_source(d) if d else "尚未標註"
    allergen_rows = [html.Div([html.Span(label, className="al-name"),
                               ui.segmented(f"me-al-{key}", TRI, f[f"allergen_{key}"])], className="al-row")
                     for key, label in cat.ALLERGENS]
    versions = MERCHANT.versions(dish_id) if d else []
    reviews = [r for r in MERCHANT.open_reviews(acc["store_id"]) if d and r["dish_id"] == dish_id]
    review_note = None
    if reviews:
        labels = "、".join(sorted({"交叉接觸" if r["allergen"] == "cross_contact" else cat.ALLERGEN_LABEL[r["allergen"]]
                                  for r in reviews}))
        review_note = html.Div(f"⚠ 平台收到顧客回報，已把「{labels}」改為未確認。請向廚房確認後重新標註並儲存。",
                               className="alert slim")
    tools = html.Div([dcc.Link("‹ 回餐點列表", href="/merchant/menu", className="b"),
                      dcc.Link("取消", href="/merchant/menu", className="b"),
                      html.Button("儲存", id="me-save", className="b a", n_clicks=0)], className="fl")
    return mui.shell("menu", html.B("新增餐點" if is_new else "編輯餐點", className="tb-title"), [
        dcc.Store(id="me-id", data=None if is_new else dish_id),
        dcc.Location(id="me-go", refresh="callback-nav"),
        html.Div(id="me-msg"),
        review_note,
        html.Div([
            html.Div([
                html.B("基本資料"),
                html.Div([html.Label("餐點名稱", htmlFor="me-name", className="tx"),
                          dcc.Input(id="me-name", value=f["name"], className="f input")], className="fld"),
                html.Div([html.Label("價格 NT$", htmlFor="me-price", className="tx"),
                          dcc.Input(id="me-price", type="number", min=1, value=f["price_twd"],
                                    className="f input")], className="fld"),
                html.Div([html.Label("餐點說明（選填）", htmlFor="me-desc", className="tx"),
                          dcc.Textarea(id="me-desc", value=f["description"] or "", className="f input area")],
                         className="fld"),
                html.Div([html.Span("餐點圖片", className="tx"),
                          dcc.Upload(id="me-img", children=html.Span("上傳圖片", className="b"),
                                     accept="image/*"),
                          html.Span(id="me-img-name", className="tx")], className="fl"),
                ui.switch("me-available", "上架販售", "下架後顧客端不會顯示這道餐點", f["available"]),
                ui.switch("me-soldout", "今日售完", "只影響今天，明天自動恢復", f["sold_out"]),
            ], className="pn"),
            html.Div([
                html.B("營養資訊"),
                html.Div("店家沒有標示就留空，顧客端會顯示「營養未標示」，不會估算。", className="tx"),
                html.Div([_num_field("me-protein", "蛋白質 g", f["protein_g"]),
                          _num_field("me-kcal", "熱量 kcal", f["kcal"]),
                          _num_field("me-fat", "脂肪 g", f["fat_g"]),
                          _num_field("me-carb", "碳水 g", f["carb_g"])], className="g4"),
            ], className="pn"),
        ], className="g11"),
        html.Div([
            html.Div([html.B("過敏原標註"), html.Span("沒有把握就選「未確認」，系統不會替你猜測", className="tx")],
                     className="fl"),
            html.Div(allergen_rows, className="al-grid"),
            html.Div([html.Label("共用設備／交叉接觸（選填）", htmlFor="me-cross", className="tx"),
                      dcc.Input(id="me-cross", value=f["cross_contact"], className="f input",
                                placeholder="例如：與蝦類料理共用油炸鍋；留空表示未確認")], className="fld"),
            dcc.Checklist(id="me-confirm", options=[{"label": "我確認以上標註正確（店家確認）", "value": "yes"}],
                          value=["yes"] if d is not None and d.get("store_confirmed_on") else [], className="ack"),
            html.Div(f"勾選後，來源顯示為「店家確認・日期」，客人會看到更高的信任標示。目前：{source}", className="tx"),
            html.Div("版本紀錄：" + ("、".join(f"v{v['version']}（{v['saved_at'][:16].replace('T', ' ')}"
                                            f"{'・店家確認' if v['confirmed'] else ''}）" for v in versions[:5])
                                  or "尚無修改"), className="tx"),
        ], className="pn"),
    ], acc, tools)


@callback(Output("me-img-name", "children"), Input("me-img", "filename"), prevent_initial_call=True)
def img_name(name):
    return f"{name}（示範版不儲存圖片）" if name else ""


@callback(Output("me-msg", "children"), Output("me-go", "pathname"), Output("me-id", "data"),
          Input("me-save", "n_clicks"),
          State("me-id", "data"), State("me-name", "value"), State("me-price", "value"),
          State("me-desc", "value"), State("me-available", "value"), State("me-soldout", "value"),
          State("me-protein", "value"), State("me-kcal", "value"), State("me-fat", "value"),
          State("me-carb", "value"), State("me-cross", "value"), State("me-confirm", "value"),
          *[State(f"me-al-{k}", "value") for k in cat.ALLERGEN_KEYS], prevent_initial_call=True)
def save(n, dish_id, name, price, desc, available, soldout, protein, kcal, fat, carb, cross, confirm, *als):
    store_id = mui.require_store()
    if not n:
        return no_update, no_update, no_update
    fields = {"name": name, "price_twd": price, "description": desc, "available": bool(available),
              "sold_out": bool(soldout), "protein_g": protein, "kcal": kcal, "fat_g": fat, "carb_g": carb,
              "cross_contact": cross, **{f"allergen_{k}": v for k, v in zip(cat.ALLERGEN_KEYS, als)}}
    try:
        new_id = MERCHANT.save_dish(store_id, dish_id, fields, confirmed=bool(confirm))
        ADMIN.store_reviewed(store_id, new_id)   # 平台要求複核的回報，店家儲存後結案
    except OrderError as e:
        return html.Div(f"⚠ 無法儲存：{e.message}", className="alert slim"), no_update, no_update
    return (html.Div("✓ 已儲存，顧客端已更新。", className="toast slim"),
            no_update if dish_id else f"/merchant/menu/{new_id}", new_id)
