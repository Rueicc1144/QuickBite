"""店家聯絡資訊：營業時間、電話、導航（D01、D06、F03）。

合作店家：營業時間與電話來自店家後台設定（M7）。
其他店家：沒有後台設定，營業時間顯示「未提供」；電話只在資料來源註記中明確寫出時才顯示，並標註來源。
"""
from __future__ import annotations

import re

from dash import html

from components import ui
from components.state import MERCHANT

PHONE_RE = re.compile(r"電話\s*[:：]?\s*(0\d{1,2}-?\d{6,8})")


def contact_info(store: dict) -> dict:
    if store.get("is_partner"):
        s = MERCHANT.get_settings(store["store_id"])
        wd, sat = s["hours_weekday"], s["hours_sat"]
        hours = f"週一至週五 {wd[0]}–{wd[1]}・週六 {sat[0]}–{sat[1]}" + ("・週日公休" if s["sunday_closed"] else "")
        phone, phone_note = (s.get("phone") or store.get("phone") or "").strip(), ""
    else:
        hours = "未提供，請以店家公告為準"
        m = PHONE_RE.search(store.get("source_note") or "")
        phone, phone_note = (m.group(1), "（取自資料來源註記，請以店家公告為準）") if m else ("", "")
    return {"hours": hours, "phone": phone, "phone_note": phone_note,
            "nav": ui.nav_url(store["address"]) if store.get("address") else None}


def call_button(info: dict, label: str = "聯絡店家"):
    if info["phone"]:
        return html.A(f"📞 {label}", href=f"tel:{info['phone'].replace('-', '')}", className="b",
                      title=f"撥打 {info['phone']}")
    return html.Button(f"{label}（店家尚未提供電話）", className="b dis", disabled=True)


def nav_button(info: dict, label: str = "導航到店"):
    if info["nav"]:
        return html.A(f"🧭 {label}", href=info["nav"], target="_blank", rel="noopener", className="b")
    return html.Button(label, className="b dis", disabled=True)


def contact_section(store: dict):
    """店家菜單頁的店家資訊區塊。"""
    info = contact_info(store)
    phone = f"{info['phone']}{info['phone_note']}" if info["phone"] else "店家尚未提供"
    return html.Div([
        html.Div([html.Span("地址", className="m kv-k"), html.Span(store.get("address") or "—")], className="r kv"),
        html.Div([html.Span("營業時間", className="m kv-k"), html.Span(info["hours"])], className="r kv"),
        html.Div([html.Span("電話", className="m kv-k"), html.Span(phone)], className="r kv"),
        html.Div([call_button(info, "撥打電話"), nav_button(info, "導航前往")], className="fl"),
    ], className="sec")
