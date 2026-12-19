"""共用 UI 元件：卡片、標籤、面板、開關。

文案規則：不出現備餐時間或等待時間，不說「免排隊」或「保證安全」。
"""
from __future__ import annotations

import math
from pathlib import Path
from urllib.parse import quote

from dash import dcc, html

from services import catalog as cat

# 高蛋白・低熱量標籤的門檻【假設】
HIGH_PROTEIN_G = 25
LOW_KCAL = 500


def is_num(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def fmt_num(v, unit="") -> str:
    if not is_num(v):
        return "—"
    return f"{v:g}{unit}" if float(v) != int(v) else f"{int(v)}{unit}"


def price(v) -> str:
    return f"NT${int(v)}"


def rating_text(v) -> str:
    return f"★ {v:.1f}" if is_num(v) else "★ —"


def walk_text(walk_min) -> str:
    return f"步行 {walk_min} 分" if walk_min is not None else ""


def header(*children, left=None):
    return html.Div([left, *children] if left is not None else list(children), className="h")


def back_button(href="/"):
    return dcc.Link("‹ 返回", href=href, className="b")


def tag(text, kind="g"):
    """kind：g 警示（橘）、gs 合作（綠）、demo 示範資料、ref 僅供參考。"""
    return html.Span(text, className=kind)


def data_tags(d: dict) -> list:
    """示範資料、僅供參考、價格以店家為準 等標示。"""
    out = []
    if not d.get("is_partner"):
        out.append(tag("僅供參考", "ref"))
    if not d.get("is_demo"):
        out.append(tag("價格以店家為準", "ref"))
    return out


def badge(kind: str, text: str):
    cls = {"ok": "ok", "warn": "warn", "bad": "g"}[kind]
    return html.Span(text, className=cls)


def nutrition_line(d: dict) -> list:
    if d.get("nutrition_unlabeled") or not d.get("has_nutrition"):
        return [html.Span("營養未標示", className="warn")]
    return [html.Span(f"蛋白質 {fmt_num(d['protein_g'], 'g')}"), html.Span(f"{fmt_num(d['kcal'])} kcal")]


def store_chip(d: dict, sort: str | None = None):
    """店名標籤。依排序方式把排序依據放在最前面（評分 → 星等、步行時間 → 分鐘），讓切換排序時看得出差別。"""
    w = walk_text(d.get("walk_min"))
    if sort == "評分":
        parts = [html.B(rating_text(d.get("rating"))), f"・{d['store_name']}"] + ([f"・{w}"] if w else [])
    elif sort == "步行時間":
        parts = [html.B(w or "步行時間未知"), f"・{d['store_name']}"]
    else:
        parts = [d["store_name"]] + ([f"・{w}"] if w else [])
    # 包成同一個 span：標籤是 flex 排版，分開的話每段文字會各自成一欄、換行時被拆開
    return dcc.Link(html.Span([*parts, " ›"]), href=f"/map?store={d['store_id']}", className="c chip-link",
                    title="在地圖上查看這家店")


SORT_DESC = {"價格": "依價格低到高", "步行時間": "依步行時間近到遠", "評分": "依店家評分高到低"}
GOAL_SORT_DESC = {"減脂": "推薦：依蛋白質÷熱量高到低（合作店家優先）",
                  "增肌": "推薦：依蛋白質高到低（合作店家優先）",
                  "不限": "推薦：未設定飲食目標，依步行時間近到遠、再看星等（合作店家優先）"}


def sort_description(sort: str, goal: str) -> str:
    return GOAL_SORT_DESC.get(goal, GOAL_SORT_DESC["不限"]) if sort == "推薦" else SORT_DESC.get(sort, sort)


def is_high_protein_low_kcal(d: dict) -> bool:
    return bool(d.get("has_nutrition")) and d["protein_g"] >= HIGH_PROTEIN_G and d["kcal"] <= LOW_KCAL


DISH_IMG_DIR = Path(__file__).resolve().parent.parent / "assets" / "dishes"


PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _illustration_bg() -> dict:
    import json
    try:
        return json.loads((DISH_IMG_DIR / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


ILLUSTRATION_BG = _illustration_bg()   # dish_id → 插畫背景色


def dish_image_file(dish_id: str) -> tuple[str, bool] | None:
    """(網址, 是否為照片)。同一道餐點有照片（docs/dish_image_prompts.md）就優先用照片，否則用插畫。
    每次都檢查檔案，所以把照片放進 assets/dishes/ 後重新整理即可，不用重啟。"""
    for ext in PHOTO_EXTS:
        p = DISH_IMG_DIR / f"{dish_id}{ext}"
        if p.exists():
            return f"/assets/dishes/{dish_id}{ext}?v={int(p.stat().st_mtime)}", True
    if (DISH_IMG_DIR / f"{dish_id}.svg").exists():
        return f"/assets/dishes/{dish_id}.svg", False
    return None


def has_dish_image(dish_id: str) -> bool:
    return dish_image_file(dish_id) is not None


def dish_image(d: dict, height: int | None = None, cls: str = "", overlay=None):
    """餐點圖片：示範餐點用程式繪製的示意插畫（tools/make_dish_images.py），角落標「示意圖」；
    沒有圖的餐點（真實店家、店家後台新增）維持灰色佔位框，不使用店家未授權的照片。"""
    style = {"height": f"{height}px"} if height else {}
    kids = list(overlay or [])
    found = dish_image_file(d["dish_id"])
    if found:
        src, is_photo = found
        if not is_photo:   # 插畫完整顯示，外框補上同色背景
            style = {**style, "background": ILLUSTRATION_BG.get(d["dish_id"], "#eee")}
        kids.append(html.Img(src=src, alt=d["name"], className="dish-img photo" if is_photo else "dish-img"))
        return html.Div(kids, className=f"i has-img {cls}".strip(), style=style)
    kids.append(html.Span("餐點圖片", className="ph"))
    return html.Div(kids, className=f"i {cls}".strip(), style=style or None)


def dish_card(d: dict, big: bool = False, sort: str | None = None):
    overlay = [tag("高蛋白・低熱量", "g d")] if big and is_high_protein_low_kcal(d) else []
    meta = nutrition_line(d) + [badge(k, t) for k, t in d.get("badges", [])]
    return html.Div([
        dcc.Link([
            dish_image(d, 130 if big else 72, overlay=overlay),
            html.Div([html.B(d["name"], className="name"), html.B(price(d["price_twd"]))],
                     className="r tight"),
            html.Div(meta, className="m meta"),
        ], href=f"/dish/{d['dish_id']}", className="card-link"),
        html.Div(data_tags(d), className="tags") if data_tags(d) else None,
        html.Div(store_chip(d, sort)),
    ], className="sc lead" if big else "sc")


def sheet(sheet_id: str, title: str, body: list, footer=None, open_=False):
    """底部面板：背景調暗，點空白處或「關閉」可關閉。"""
    return html.Div([
        html.Div(id=f"{sheet_id}-backdrop", className="backdrop", n_clicks=0),
        html.Div([
            html.Div([html.B(title, style={"fontSize": "18px"}),
                      html.Button("關閉", id=f"{sheet_id}-close", className="b", n_clicks=0)], className="r"),
            html.Div(body, className="sheet-body"),
            footer,
        ], className="sheet-panel"),
    ], id=sheet_id, className="sheet open" if open_ else "sheet")


def chips(component_id, options, value, multi=False):
    """標籤式單選／複選（觸控目標 ≥ 44px）。"""
    cls = "chips"
    if multi:
        return dcc.Checklist(id=component_id, options=options, value=value, className=cls,
                             inline=True, labelClassName="c")
    return dcc.RadioItems(id=component_id, options=options, value=value, className=cls,
                          inline=True, labelClassName="c")


def segmented(component_id, options, value):
    return dcc.RadioItems(id=component_id, options=options, value=value, className="s",
                          inline=True, labelClassName="seg")


def switch(component_id, label, desc, value: bool):
    """開關：用文字「開／關」標示狀態，不只靠顏色。"""
    return html.Div([
        html.Div([html.B(label), html.Div(desc, className="m")]),
        dcc.Checklist(id=component_id, options=[{"label": "", "value": "on"}],
                      value=["on"] if value else [], className="sw-check", labelClassName="sw"),
    ], className="r")


def switch_only(component_id, value: bool):
    """不帶說明文字的開關（已有旁邊的標籤時使用）。"""
    return dcc.Checklist(id=component_id, options=[{"label": "", "value": "on"}],
                         value=["on"] if value else [], className="sw-check", labelClassName="sw")


ALLERGEN_OPTIONS =[{"label": label, "value": key} for key, label in cat.ALLERGENS]


def allergen_state_view(state: str):
    if state == cat.FREE:
        return html.Span("✓ 不含", className="ok")
    if state == cat.CONTAINS:
        return html.Span("⚠ 含有", className="g")
    return html.Span("？ 未確認（無標註依據）", className="m")


def nav_url(address: str) -> str:
    """導航前往：開啟地圖 App 的路線規劃（只是連結，不抓取任何資料）。"""
    return f"https://www.google.com/maps/dir/?api=1&destination={quote(address)}"


def order_blocked_reason(d: dict) -> str | None:
    """合作店家餐點目前不能下單的原因（顯示在按鈕上）。"""
    if d.get("suspended", False):
        return "暫停合作中"
    if not d.get("accepting", True):
        return "今日暫停接單"
    if not d.get("available", True):
        return "已下架"
    if d.get("sold_out"):
        return "今日售完"
    return None


def fav_button(store_id: str, favorites) -> html.Button:
    """收藏店家按鈕：用文字加符號表示狀態，不只靠顏色。"""
    on = store_id in (favorites or [])
    return html.Button("♥ 已收藏" if on else "♡ 收藏店家", id={"type": "fav", "store": store_id}, n_clicks=0,
                       className="b sm on-btn" if on else "b sm", **{"aria-pressed": "true" if on else "false"})


DEMO_SOURCE_PREFIXES = ("示範資料（虛構），", "示範資料（虛構）", "示範資料：", "示範：")


def clean_source(text, is_demo: bool) -> str:
    """資料來源的顯示文字。示範資料的來源欄位寫著「示範資料（虛構）」之類的字，CSV 保留原樣，
    畫面上只顯示一般的來源說明（報告時口頭說明這些是示範資料）。"""
    text = (text or "").strip()
    if not is_demo:
        return text or "—"
    for p in DEMO_SOURCE_PREFIXES:
        if text.startswith(p):
            text = text[len(p):]
    if not text or "虛構" in text or "展示" in text:
        return "店家提供"
    return text


def login_prompt(next_path: str, text: str = "登入後才能查看訂單"):
    return html.Div([html.Div(text, className="m"),
                     dcc.Link("登入或註冊", href=f"/login?next={quote(next_path)}", className="b a wide")],
                    className="bd")


SAFETY_NOTE = "資料為團隊依公開菜單標註，依標註結果過濾；嚴重過敏者請向店家再確認。"
