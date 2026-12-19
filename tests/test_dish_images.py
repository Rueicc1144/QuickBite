"""餐點圖片：照片優先於插畫；插畫上畫出的食材必須跟過敏原標註一致。"""
import importlib.util
from pathlib import Path

from components import ui
from services import catalog as cat

ROOT = Path(__file__).resolve().parent.parent

# 插畫元素 → 代表的過敏原
INGREDIENT_ALLERGEN = {
    "sesame": "sesame", "tahini": "sesame",
    "egg": "egg", "egg_braised": "egg",
    "shrimp": "crustacean", "crab": "crustacean",
    "salmon": "fish", "salmon_smoked": "fish", "salmon_flake": "fish", "white_fish": "fish", "mackerel": "fish",
    "feta": "milk", "yogurt": "milk",
    "crouton": "gluten",
    "nuts": "nuts",
    "tofu": "soy", "edamame": "soy",
}


def _specs():
    spec = importlib.util.spec_from_file_location("make_dish_images", ROOT / "tools" / "make_dish_images.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SPECS


def test_illustrations_only_show_labeled_allergens():
    _, dishes = cat.catalog()
    problems = []
    for dish_id, (_container, base, prot, sides, garn) in _specs().items():
        for item in [base, prot, *sides, *garn]:
            allergen = INGREDIENT_ALLERGEN.get(item)
            if allergen and dishes.loc[dish_id, f"allergen_{allergen}"] != cat.CONTAINS:
                problems.append(f"{dish_id} 畫了 {item}，但{cat.ALLERGEN_LABEL[allergen]}標為"
                                f"「{dishes.loc[dish_id, f'allergen_{allergen}']}」")
    assert problems == []


def test_every_demo_dish_has_an_image():
    _, dishes = cat.catalog()
    missing = [d for d in dishes[dishes.is_demo].index if not ui.has_dish_image(d)]
    assert missing == []
    assert not ui.has_dish_image("D01")          # 真實店家沒有授權照片，維持佔位框


def test_photo_takes_priority(tmp_path, monkeypatch):
    (tmp_path / "MD01.svg").write_text("<svg/>", encoding="utf-8")
    monkeypatch.setattr(ui, "DISH_IMG_DIR", tmp_path)
    assert ui.dish_image_file("MD01") == ("/assets/dishes/MD01.svg", False)
    (tmp_path / "MD01.jpg").write_bytes(b"\xff\xd8\xff")
    src, is_photo = ui.dish_image_file("MD01")
    assert is_photo and src.startswith("/assets/dishes/MD01.jpg?v=")
    assert ui.dish_image_file("MD99") is None
