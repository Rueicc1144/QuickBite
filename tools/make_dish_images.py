"""產生示範餐點（MD01–MD30）的扁平風格示意插畫（SVG，俯視角）。

畫面上的食材必須跟 data/demo_dishes.csv 的過敏原標註一致：標「不含」的食材不能畫，「未確認」的也不要特意畫。
寫實照片的提示詞見 docs/dish_image_prompts.md；assets/dishes/ 有同名照片時，畫面會優先用照片。

純程式繪製，不使用任何外部圖片，沒有版權問題。畫面上會標「示意圖」，不當作真實照片。
用法：python tools/make_dish_images.py   → 輸出到 assets/dishes/<dish_id>.svg
"""
from __future__ import annotations

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "dishes"
W, H = 400, 300
CX, CY = 200, 152

BG = ["#F6E7D8", "#E6F0E3", "#F3E9F5", "#E4EEF5", "#FBEFD5", "#F5E3E0", "#E9EDE0", "#EAE6F2"]

# 每道餐點：容器、底（主食）、主菜、配菜、點綴
SPECS = {
    "MD01": ("bowl", "quinoa", "chicken", ["broccoli", "corn", "tomato"], []),      # 不含芝麻
    "MD02": ("plate", "greens", "salmon", ["tomato", "lemon"], []),
    "MD03": ("bento", "greens", "tofu", ["chicken_shred", "carrot"], ["sesame"]),
    "MD04": ("bowl", "quinoa", "shrimp", ["avocado", "corn"], []),
    "MD05": ("bowl", "rice", "beef", ["onion"], ["scallion"]),                     # 芝麻未確認，不畫
    "MD06": ("plate", "greens", "beef", ["tomato", "onion"], []),
    "MD07": ("bento", "rice", "braised_pork", ["greens_side", "carrot"], []),       # 不含蛋：不畫滷蛋
    "MD08": ("plate", "greens", "chicken", ["tomato", "olive", "feta"], []),
    "MD09": ("box", "onigiri", "salmon_flake", ["edamame"], []),
    "MD10": ("bento", "brown_rice", "chicken_thigh", ["broccoli", "carrot"], ["sesame"]),
    "MD11": ("bento", "quinoa", "white_fish", ["broccoli", "lemon"], []),
    "MD12": ("plate", "greens", "shrimp", ["egg", "tomato"], []),
    "MD13": ("bowl", "rice", "beef", ["broccoli", "carrot"], []),
    "MD14": ("bento", "sweet_potato", "chicken", ["broccoli", "corn"], []),
    "MD15": ("bowl", "rice", "chicken", ["cabbage"], ["chili", "scallion"]),
    "MD16": ("bento", "rice", "pork", ["cabbage", "carrot"], ["garlic"]),
    "MD17": ("bento", "rice", "chicken_double", ["broccoli"], []),
    "MD18": ("bento", "rice", "mackerel", ["greens_side", "lemon"], []),
    "MD19": ("bento", "rice", "drumstick", ["egg_braised", "greens_side"], []),
    "MD20": ("bento", "rice", "tofu", ["mushroom", "edamame"], ["sesame"]),
    "MD21": ("plate", "fried_rice", "shrimp", ["peas"], ["scallion"]),
    "MD22": ("bento", "rice", "stew", ["greens_side"], []),
    "MD23": ("plate", "greens", "chicken", ["avocado", "crouton", "feta"], []),
    "MD24": ("plate", "greens", "roast_veg", ["nuts"], []),
    "MD25": ("plate", "greens", "salmon_smoked", ["yogurt", "tomato"], []),
    "MD26": ("bowl", "quinoa", "chickpea", ["carrot", "greens_side"], ["tahini"]),
    "MD27": ("bento", "rice", "crab", ["asparagus"], []),
    "MD28": ("bento", "rice", "chicken_thigh", ["cabbage"], ["scallion"]),
    "MD29": ("bento", "brown_rice", "white_fish", ["greens_side"], ["ginger", "scallion"]),
    "MD30": ("plate", "risotto", "mushroom_big", ["peas"], ["parsley"]),
}


class Canvas:
    def __init__(self, seed: str):
        self.r = random.Random(seed)
        self.parts: list[str] = []

    def add(self, s: str):
        self.parts.append(s)

    def u(self, a, b):
        return self.r.uniform(a, b)


# ---------- 區域：在區域內隨機取點 ----------
class Circle:
    def __init__(self, cx, cy, rad, a0=0.0, a1=360.0, r0=0.0):
        self.cx, self.cy, self.rad, self.a0, self.a1, self.r0 = cx, cy, rad, a0, a1, r0

    def point(self, c: Canvas, margin=0):
        a = math.radians(c.u(self.a0, self.a1))
        d = math.sqrt(c.u((self.r0 / self.rad) ** 2, 1)) * (self.rad - margin)
        return self.cx + d * math.cos(a), self.cy + d * math.sin(a)

    def center(self):
        a = math.radians((self.a0 + self.a1) / 2)
        d = (self.r0 + self.rad) / 2 if self.a1 - self.a0 < 359 else 0
        return self.cx + d * math.cos(a), self.cy + d * math.sin(a)


class Rect:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    def point(self, c: Canvas, margin=0):
        return c.u(self.x + margin, self.x + self.w - margin), c.u(self.y + margin, self.y + self.h - margin)

    def center(self):
        return self.x + self.w / 2, self.y + self.h / 2


# ---------- 主食（底） ----------
def grains(c, region, colors, n, size=(5, 2.6)):
    for _ in range(n):
        x, y = region.point(c, 3)
        c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{size[0]}" ry="{size[1]}" fill="{c.r.choice(colors)}" '
              f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"/>')


def base(c, kind, region, clip):
    fills = {"rice": "#FBF8EF", "brown_rice": "#D8B98C", "quinoa": "#EAD9AE", "fried_rice": "#F1CB63",
             "risotto": "#F2E2B9", "greens": "#7DB463", "sweet_potato": "#F0A54A", "onigiri": "#F4F1E8"}
    c.add(f'<g clip-path="url(#{clip})"><rect x="0" y="0" width="{W}" height="{H}" fill="{fills.get(kind, "#eee")}"/>')
    if kind == "rice":
        grains(c, region, ["#FFFFFF", "#F1ECDD", "#FAF6EA"], 260)
    elif kind == "brown_rice":
        grains(c, region, ["#C9A26F", "#E3C79E", "#B88E5C", "#7A5A7A"], 260)
    elif kind == "quinoa":
        for _ in range(420):
            x, y = region.point(c, 2)
            col = c.r.choice(["#F3E6C3", "#E0C88F", "#F7EED3", "#B5483B", "#3A3330"]) if c.r.random() < 0.9 \
                else "#B5483B"
            c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{col}"/>')
    elif kind == "fried_rice":
        grains(c, region, ["#F6D879", "#EDB94A", "#FBE7A6"], 280)
        for _ in range(26):
            x, y = region.point(c, 4)
            c.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="7" height="5" rx="1.5" fill="#F7E07A" stroke="#E8B53C"/>')
    elif kind == "risotto":
        grains(c, region, ["#F7EBCB", "#EAD49E", "#FFF6DE"], 260, (4.5, 2.8))
    elif kind == "greens":
        for _ in range(85):
            x, y = region.point(c, 0)
            col = c.r.choice(["#4E9A48", "#79B85A", "#A6CF6B", "#3F7D3B", "#94C25E"])
            c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{c.u(14, 24):.0f}" ry="{c.u(7, 11):.0f}" fill="{col}" '
                  f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})" opacity=".95"/>')
            c.add(f'<line x1="{x - 8:.1f}" y1="{y:.1f}" x2="{x + 8:.1f}" y2="{y:.1f}" stroke="#E7F2CF" stroke-width="1" '
                  f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})" opacity=".7"/>')
    elif kind == "sweet_potato":
        for _ in range(22):
            x, y = region.point(c, 8)
            s = c.u(16, 24)
            c.add(f'<rect x="{x - s / 2:.1f}" y="{y - s / 2:.1f}" width="{s:.1f}" height="{s * .8:.1f}" rx="5" '
                  f'fill="#F2A64C" stroke="#8E4A6B" stroke-width="2.5" transform="rotate({c.u(0, 90):.0f} {x:.1f} {y:.1f})"/>')
    c.add("</g>")


# ---------- 主菜與配菜 ----------
def slices(c, region, n, color, edge, line=None, w=46, h=18):
    x0, y0 = region.center()
    ang = c.u(-30, 30)
    for i in range(n):
        dx = (i - (n - 1) / 2) * (h * 0.75)
        x, y = x0 + dx * math.cos(math.radians(ang + 90)), y0 + dx * math.sin(math.radians(ang + 90))
        c.add(f'<g transform="rotate({ang + c.u(-4, 4):.0f} {x:.1f} {y:.1f})">'
              f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w}" height="{h}" rx="{h / 2 - 2:.0f}" '
              f'fill="{color}" stroke="{edge}" stroke-width="2"/>')
        if line:
            for k in (-1, 0, 1):
                lx = x + k * w / 4
                c.add(f'<line x1="{lx - 4:.1f}" y1="{y - h / 2 + 3:.1f}" x2="{lx + 4:.1f}" y2="{y + h / 2 - 3:.1f}" '
                      f'stroke="{line}" stroke-width="2.5" stroke-linecap="round"/>')
        c.add("</g>")


SCALABLE = {"chicken", "chicken_double", "chicken_thigh", "salmon", "beef", "pork", "white_fish", "mackerel",
            "drumstick", "stew"}


def protein(c, kind, region, scale=1.0):
    """主菜。單一塊狀的主菜（雞胸片、魚排…）依容器放大，讓主菜一眼看得出來。"""
    if scale != 1.0 and kind in SCALABLE:
        x, y = region.center()
        c.add(f'<g transform="translate({x:.1f} {y:.1f}) scale({scale}) translate({-x:.1f} {-y:.1f})">')
        _protein(c, kind, region)
        c.add("</g>")
    else:
        _protein(c, kind, region)


def _protein(c, kind, region):
    x, y = region.center()
    if kind in ("chicken", "chicken_double"):
        slices(c, region, 7 if kind == "chicken_double" else 5, "#F3D7AE", "#D9A46B", "#B57A45")
    elif kind == "chicken_thigh":
        c.add(f'<path d="M{x - 40},{y - 6} q10,-30 42,-24 q38,6 36,30 q-4,26 -40,26 q-34,0 -38,-32z" fill="#C88645" '
              f'stroke="#8E5527" stroke-width="2.5"/>')
        for k in range(4):
            c.add(f'<path d="M{x - 28 + k * 16},{y - 14} l10,22" stroke="#7A421A" stroke-width="3" stroke-linecap="round"/>')
        c.add(f'<ellipse cx="{x - 6}" cy="{y - 10}" rx="14" ry="5" fill="#E2A863" opacity=".7"/>')
    elif kind in ("salmon", "salmon_smoked"):
        if kind == "salmon":
            c.add(f'<rect x="{x - 42}" y="{y - 24}" width="84" height="48" rx="12" fill="#F08A5D" stroke="#C9623B" stroke-width="2.5"/>')
            for k in range(-2, 3):
                c.add(f'<path d="M{x + k * 15 - 6},{y - 22} q8,22 0,44" stroke="#FCD3BF" stroke-width="3" fill="none"/>')
            c.add(f'<rect x="{x - 42}" y="{y - 24}" width="84" height="9" rx="4" fill="#B8B2AA" opacity=".8"/>')
        else:
            for k in range(4):
                px, py = region.point(c, 22)
                c.add(f'<path d="M{px - 24},{py} q24,-22 48,0 q-24,14 -48,0z" fill="#F48A64" stroke="#D76A45" stroke-width="2"/>')
                c.add(f'<path d="M{px - 16},{py - 3} q16,-10 32,0" stroke="#FFD2C0" stroke-width="2" fill="none"/>')
    elif kind == "salmon_flake":
        for _ in range(16):
            px, py = region.point(c, 6)
            c.add(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{c.u(4, 7):.1f}" fill="#F39469" stroke="#DA7148"/>')
    elif kind == "beef":
        slices(c, region, 5, "#9A5340", "#6E3527", "#C98B78", w=50, h=20)
    elif kind == "pork":
        slices(c, region, 4, "#E0A97C", "#B57A4E", "#F3D2B2", w=52, h=22)
    elif kind == "braised_pork":
        c.add(f'<ellipse cx="{x}" cy="{y}" rx="46" ry="36" fill="#8A4521" opacity=".9"/>')
        for _ in range(22):
            a, d = c.u(0, 2 * math.pi), math.sqrt(c.u(0, 1))
            px, py = x + 36 * d * math.cos(a), y + 27 * d * math.sin(a)
            c.add(f'<rect x="{px - 6:.1f}" y="{py - 5:.1f}" width="12" height="10" rx="3" '
                  f'fill="{c.r.choice(["#5E2A12", "#7A3B1E", "#A4612F"])}" stroke="#4A200C" stroke-width=".8"/>')
        c.add(f'<ellipse cx="{x - 10}" cy="{y - 12}" rx="16" ry="6" fill="#C77A3E" opacity=".45"/>')
    elif kind == "tofu":
        for _ in range(8):
            px, py = region.point(c, 14)
            c.add(f'<rect x="{px - 13:.1f}" y="{py - 13:.1f}" width="26" height="26" rx="4" fill="#FBF1D6" stroke="#E2C58E" '
                  f'stroke-width="2.5" transform="rotate({c.u(-20, 20):.0f} {px:.1f} {py:.1f})"/>')
    elif kind == "chicken_shred":
        pass
    elif kind == "shrimp":
        for _ in range(5):
            px, py = region.point(c, 18)
            a = c.u(0, 360)
            c.add(f'<g transform="rotate({a:.0f} {px:.1f} {py:.1f})"><path d="M{px - 14},{py + 6} a16,16 0 1,1 26,-8" '
                  f'stroke="#F07D4E" stroke-width="11" fill="none" stroke-linecap="round"/>'
                  f'<path d="M{px - 14},{py + 6} a16,16 0 1,1 26,-8" stroke="#FFC4A3" stroke-width="3" fill="none" '
                  f'stroke-dasharray="3 5"/><path d="M{px - 18},{py + 10} l-8,4 l2,-9z" fill="#E0623A"/></g>')
    elif kind == "white_fish":
        c.add(f'<rect x="{x - 44}" y="{y - 22}" width="88" height="44" rx="16" fill="#F6EFE2" stroke="#D7B98B" stroke-width="3"/>')
        c.add(f'<rect x="{x - 44}" y="{y - 22}" width="88" height="10" rx="5" fill="#E7C891"/>')
    elif kind == "mackerel":
        c.add(f'<path d="M{x - 54},{y} q20,-28 74,-20 q30,6 34,20 q-4,14 -34,20 q-54,8 -74,-20z" fill="#9EABB8" '
              f'stroke="#5C6977" stroke-width="2.5"/>')
        for k in range(5):
            c.add(f'<path d="M{x - 34 + k * 16},{y - 14} q6,14 0,28" stroke="#4A5563" stroke-width="3" fill="none"/>')
        c.add(f'<ellipse cx="{x + 4}" cy="{y - 2}" rx="18" ry="6" fill="#2F2A26" opacity=".35"/>')
    elif kind == "drumstick":
        c.add(f'<path d="M{x - 38},{y + 4} q0,-34 34,-34 q30,0 34,26 q2,20 -28,26 q-40,10 -40,-18z" fill="#A9622E" stroke="#6F3A15" stroke-width="2.5"/>')
        c.add(f'<rect x="{x + 26}" y="{y + 8}" width="34" height="9" rx="4.5" fill="#F3E7D2" stroke="#C9B48F" '
              f'transform="rotate(25 {x + 26} {y + 8})"/>')
        c.add(f'<ellipse cx="{x - 8}" cy="{y - 12}" rx="14" ry="6" fill="#D08A4A" opacity=".7"/>')
    elif kind == "stew":
        c.add(f'<ellipse cx="{x}" cy="{y}" rx="56" ry="38" fill="#B5432E"/>')
        for _ in range(9):
            px, py = region.point(c, 22)
            c.add(f'<rect x="{px - 9:.1f}" y="{py - 8:.1f}" width="18" height="16" rx="4" fill="{c.r.choice(["#6E2E1C", "#E6873A", "#8C3A22"])}"/>')
    elif kind == "chickpea":
        for _ in range(26):
            px, py = region.point(c, 8)
            c.add(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="8" fill="#E6C27D" stroke="#C49A52" stroke-width="1.5"/>'
                  f'<circle cx="{px - 2:.1f}" cy="{py - 2:.1f}" r="2.5" fill="#F3DDA8"/>')
    elif kind == "crab":
        for _ in range(7):
            px, py = region.point(c, 16)
            c.add(f'<g transform="rotate({c.u(-30, 30):.0f} {px:.1f} {py:.1f})"><rect x="{px - 20:.1f}" y="{py - 6:.1f}" '
                  f'width="40" height="12" rx="5" fill="#FBF3EA"/><rect x="{px - 20:.1f}" y="{py - 6:.1f}" width="40" '
                  f'height="5" rx="2.5" fill="#E8503A"/></g>')
    elif kind == "roast_veg":
        for _ in range(14):
            px, py = region.point(c, 14)
            col = c.r.choice(["#F0A24A", "#7FAF4E", "#D9534F", "#F4C542"])
            c.add(f'<rect x="{px - 12:.1f}" y="{py - 10:.1f}" width="24" height="20" rx="6" fill="{col}" stroke="#7A5230" '
                  f'stroke-width="1.5" opacity=".95"/>')
    elif kind == "mushroom_big":
        for _ in range(7):
            mushroom(c, *region.point(c, 16), 13)


def mushroom(c, x, y, s=9):
    c.add(f'<path d="M{x - s},{y} a{s},{s * .8} 0 0,1 {2 * s},0z" fill="#9A6B45" stroke="#6E4A2C" stroke-width="1.5"/>'
          f'<rect x="{x - s * .3:.1f}" y="{y:.1f}" width="{s * .6:.1f}" height="{s * .8:.1f}" rx="2" fill="#EAD9BD"/>')


def side(c, kind, region):
    def scatter(n, margin, draw):
        for _ in range(n):
            draw(*region.point(c, margin))
    if kind == "chicken_shred":
        for _ in range(16):
            x, y = region.point(c, 10)
            c.add(f'<path d="M{x - 12:.1f},{y:.1f} q12,-5 24,0" stroke="{c.r.choice(["#F1D3A6", "#E6BE86"])}" stroke-width="5" '
                  f'fill="none" stroke-linecap="round" transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"/>')
        return
    if kind == "broccoli":
        def b(x, y):
            c.add(f'<rect x="{x - 3:.1f}" y="{y:.1f}" width="6" height="14" rx="2" fill="#8DBF6A"/>')
            for dx, dy in ((-7, -2), (7, -2), (0, -8), (-4, 4), (5, 4)):
                c.add(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="7" fill="{c.r.choice(["#2F7D3A", "#3E8F45", "#4FA052"])}"/>')
        scatter(4, 16, b)
    elif kind == "corn":
        scatter(20, 6, lambda x, y: c.add(f'<rect x="{x - 4:.1f}" y="{y - 4:.1f}" width="8" height="8" rx="2.5" fill="#F7CF3B" stroke="#E0AE1F"/>'))
    elif kind == "tomato":
        def t(x, y):
            c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="#E2412E"/><circle cx="{x - 4:.1f}" cy="{y - 4:.1f}" r="3" fill="#F7A08F"/>'
                  f'<path d="M{x - 4:.1f},{y - 9:.1f} l4,3 l4,-3" stroke="#3E7B2F" stroke-width="2" fill="none"/>')
        scatter(3, 14, t)
    elif kind == "lemon":
        x, y = region.point(c, 22)
        c.add(f'<path d="M{x - 20:.1f},{y:.1f} a20,20 0 0,1 40,0z" fill="#F7DA45" stroke="#E2B01C" stroke-width="3"/>')
        for k in (-1, 0, 1):
            c.add(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + 13 * math.sin(k * .8):.1f}" y2="{y - 13 * math.cos(k * .8):.1f}" stroke="#FFF3B0" stroke-width="2"/>')
    elif kind == "avocado":
        for _ in range(4):
            x, y = region.point(c, 16)
            c.add(f'<g transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"><path d="M{x - 18:.1f},{y:.1f} q18,-16 36,0 q-18,10 -36,0z" '
                  f'fill="#B5D77A" stroke="#3E6B2A" stroke-width="3"/></g>')
    elif kind == "carrot":
        scatter(9, 8, lambda x, y: c.add(f'<rect x="{x - 9:.1f}" y="{y - 2.5:.1f}" width="18" height="5" rx="2.5" fill="#F28A2E" '
                                          f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"/>'))
    elif kind == "onion":
        scatter(8, 8, lambda x, y: c.add(f'<path d="M{x - 9:.1f},{y:.1f} q9,-8 18,0" stroke="#F1E3C8" stroke-width="3" fill="none"/>'))
    elif kind in ("egg", "egg_braised"):
        x, y = region.point(c, 22)
        white = "#FFFFFF" if kind == "egg" else "#A8683A"
        c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="20" ry="16" fill="{white}" stroke="#D9C9AE" stroke-width="2"/>'
              f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="#F5B731"/>')
    elif kind == "greens_side":
        scatter(7, 10, lambda x, y: c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="13" ry="7" fill="{c.r.choice(["#4E9A48", "#79B85A"])}" '
                                           f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"/>'))
    elif kind == "olive":
        scatter(6, 10, lambda x, y: c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="7" ry="5" fill="#4A2E3F"/><circle cx="{x:.1f}" cy="{y:.1f}" r="2" fill="#8E5F74"/>'))
    elif kind == "feta":
        scatter(7, 8, lambda x, y: c.add(f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" rx="2" fill="#FFFDF6" stroke="#E6E0CF"/>'))
    elif kind == "crouton":
        scatter(7, 8, lambda x, y: c.add(f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" rx="3" fill="#D9A35C" stroke="#A8732F"/>'))
    elif kind == "nuts":
        scatter(12, 6, lambda x, y: c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="6" ry="4" fill="#A8723F" stroke="#6E4520" '
                                           f'transform="rotate({c.u(0, 180):.0f} {x:.1f} {y:.1f})"/>'))
    elif kind == "yogurt":
        x, y = region.point(c, 22)
        c.add(f'<path d="M{x - 18:.1f},{y:.1f} q0,-16 18,-16 q18,0 18,16 q0,12 -18,12 q-18,0 -18,-12z" fill="#FFFFFF" stroke="#E5E1D8" stroke-width="2"/>')
    elif kind == "edamame":
        scatter(9, 8, lambda x, y: c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="8" ry="5.5" fill="#7DBB4A" stroke="#4F8A2C"/>'))
    elif kind == "mushroom":
        scatter(6, 10, lambda x, y: mushroom(c, x, y))
    elif kind == "cabbage":
        scatter(14, 6, lambda x, y: c.add(f'<path d="M{x - 10:.1f},{y:.1f} q10,-6 20,0" stroke="{c.r.choice(["#D8EBB5", "#BFDD92"])}" '
                                           f'stroke-width="3" fill="none"/>'))
    elif kind == "peas":
        scatter(14, 6, lambda x, y: c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#6FB33F" stroke="#4E8A2A"/>'))
    elif kind == "asparagus":
        for _ in range(5):
            x, y = region.point(c, 18)
            c.add(f'<g transform="rotate({c.u(-20, 20):.0f} {x:.1f} {y:.1f})"><rect x="{x - 26:.1f}" y="{y - 3.5:.1f}" width="52" '
                  f'height="7" rx="3.5" fill="#6DAE45"/><path d="M{x + 22:.1f},{y - 6:.1f} l10,6 l-10,6z" fill="#4E8A2C"/></g>')


def garnish(c, kind, region):
    def scatter(n, draw):
        for _ in range(n):
            draw(*region.point(c, 6))
    if kind == "sesame":
        scatter(30, lambda x, y: c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="2" ry="1.2" fill="#F5E8C7" stroke="#C9B183" stroke-width=".5"/>'))
    elif kind == "scallion":
        scatter(22, lambda x, y: c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="none" stroke="#5DAA3C" stroke-width="2"/>'))
    elif kind == "chili":
        scatter(16, lambda x, y: c.add(f'<rect x="{x - 3:.1f}" y="{y - 1.5:.1f}" width="6" height="3" rx="1.5" fill="#D7261E"/>'))
    elif kind == "garlic":
        scatter(12, lambda x, y: c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#F3E2B6" stroke="#CFAE6A"/>'))
    elif kind == "ginger":
        scatter(14, lambda x, y: c.add(f'<rect x="{x - 7:.1f}" y="{y - 1:.1f}" width="14" height="2.5" rx="1" fill="#E9C84E"/>'))
    elif kind == "tahini":
        x, y = region.center()
        c.add(f'<path d="M{x - 60},{y - 20} q30,30 60,0 t60,0" stroke="#E9D3A1" stroke-width="5" fill="none" stroke-linecap="round" opacity=".95"/>')
    elif kind == "parsley":
        scatter(18, lambda x, y: c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="#3E8F3A"/>'))


# ---------- 容器 ----------
def render(dish_id: str, spec) -> str:
    container, base_kind, prot, sides, garn = spec
    c = Canvas(dish_id)
    bg = bg_of(dish_id)
    c.add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img">')
    c.add(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
    for _ in range(14):   # 桌面紋理
        x, y = c.u(0, W), c.u(0, H)
        c.add(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{c.u(2, 5):.0f}" fill="#FFFFFF" opacity=".35"/>')

    if container in ("bowl", "plate"):
        R = 118 if container == "plate" else 108
        c.add(f'<ellipse cx="{CX + 6}" cy="{CY + 10}" rx="{R + 8}" ry="{R + 4}" fill="#000" opacity=".10"/>')
        if container == "plate":
            c.add(f'<circle cx="{CX}" cy="{CY}" r="{R}" fill="#FFFFFF" stroke="#E6E1D8" stroke-width="3"/>')
            inner = R - 22
        else:
            c.add(f'<circle cx="{CX}" cy="{CY}" r="{R}" fill="#2F3B45"/><circle cx="{CX}" cy="{CY}" r="{R - 8}" fill="#3D4B57"/>')
            inner = R - 14
        c.add(f'<defs><clipPath id="in-{dish_id}"><circle cx="{CX}" cy="{CY}" r="{inner}"/></clipPath></defs>')
        whole = Circle(CX, CY, inner)
        base(c, base_kind, whole, f"in-{dish_id}")
        c.add(f'<g clip-path="url(#in-{dish_id})">')   # 主菜放大後裁在碗／盤內，不壓到碗緣
        protein(c, prot, Circle(CX, CY, inner - 18, -70, 70, inner * .1) if prot != "stew" else Circle(CX + 24, CY, 44),
                scale=1.4)
        c.add("</g>")
        n = max(len(sides), 1)
        for i, s in enumerate(sides):
            a0 = 110 + i * 140 / n
            side(c, s, Circle(CX, CY, inner - 6, a0, a0 + 140 / n, inner * .3))
        for g in garn:
            garnish(c, g, Circle(CX, CY, inner - 10))
    else:  # bento / box
        x0, y0, bw, bh = 58, 44, 284, 214
        c.add(f'<rect x="{x0 + 8}" y="{y0 + 10}" width="{bw}" height="{bh}" rx="18" fill="#000" opacity=".10"/>')
        frame = "#2F3B45" if container == "bento" else "#C99A5B"
        c.add(f'<rect x="{x0}" y="{y0}" width="{bw}" height="{bh}" rx="18" fill="{frame}"/>')
        left = Rect(x0 + 10, y0 + 10, bw * .52, bh - 20)
        rt = Rect(x0 + 18 + bw * .52, y0 + 10, bw * .48 - 28, (bh - 28) * .55)
        rb = Rect(x0 + 18 + bw * .52, y0 + 18 + (bh - 28) * .55, bw * .48 - 28, (bh - 28) * .45)
        inside = "#3D4B57" if container == "bento" else "#E8C793"
        for r in (left, rt, rb):
            c.add(f'<rect x="{r.x:.1f}" y="{r.y:.1f}" width="{r.w:.1f}" height="{r.h:.1f}" rx="10" fill="{inside}"/>')
        c.add(f'<defs><clipPath id="l-{dish_id}"><rect x="{left.x}" y="{left.y}" width="{left.w}" height="{left.h}" rx="10"/></clipPath></defs>')
        if base_kind == "onigiri":
            c.add(f'<g clip-path="url(#l-{dish_id})"><rect x="0" y="0" width="{W}" height="{H}" fill="#F0D9A8"/></g>')
            for k, (ox, oy) in enumerate(((left.x + 40, left.y + 50), (left.x + 105, left.y + 130))):
                c.add(f'<path d="M{ox},{oy - 38} l38,66 h-76z" fill="#F7F4EC" stroke="#DCD5C4" stroke-width="2" stroke-linejoin="round"/>'
                      f'<rect x="{ox - 22}" y="{oy + 8}" width="44" height="20" rx="3" fill="#1F2A22"/>')
                for _ in range(14):
                    px, py = ox + c.u(-14, 14), oy + c.u(-22, 4)
                    c.add(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2" fill="#7A5A7A" opacity=".6"/>')
        else:
            base(c, base_kind, left, f"l-{dish_id}")
        if prot == "braised_pork":          # 滷肉飯：滷肉鋪在飯上
            protein(c, prot, left)
        else:
            protein(c, prot, rt, scale=1.2)
        if sides:
            side(c, sides[0], rb)
        for s in sides[1:]:
            side(c, s, rt)
        for g in garn:
            garnish(c, g, left)
    c.add("</svg>")
    return "".join(c.parts)


def bg_of(dish_id: str) -> str:
    return BG[int(dish_id[2:]) % len(BG)]


def main():
    import json
    OUT.mkdir(parents=True, exist_ok=True)
    for dish_id, spec in SPECS.items():
        (OUT / f"{dish_id}.svg").write_text(render(dish_id, spec), encoding="utf-8")
    # 圖片背景色清單：畫面用 object-fit: contain 完整顯示插畫，外框填同樣的底色，任何長寬比都不會裁到餐點
    (OUT / "index.json").write_text(json.dumps({d: bg_of(d) for d in SPECS}, indent=1), encoding="utf-8")
    print(f"wrote {len(SPECS)} images to {OUT}")


if __name__ == "__main__":
    main()
