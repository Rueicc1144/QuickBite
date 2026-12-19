"""文案規則（CLAUDE.md 第 3 節、system-design 第 11 章案例 7）：畫面程式碼不得出現禁用說法。"""
import ast
from pathlib import Path

from components import ui

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = ["備餐時間", "多久可取餐", "免排隊", "保證安全", "等待時間", "預計完成"]


def ui_strings(path: Path) -> list[str]:
    """檔案中所有字串常數（略過 docstring，那是給開發者看的規則說明）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]


def test_no_forbidden_copy_in_ui_code():
    files = list((ROOT / "pages").rglob("*.py")) + list((ROOT / "components").rglob("*.py"))
    assert files
    hits = [(str(f.relative_to(ROOT)), w) for f in files for s in ui_strings(f) for w in FORBIDDEN if w in s]
    assert hits == []


# 示範資料在畫面上不另外標示，報告時口頭說明（2026-12-19 定案）；demo 用的操作只在 ?demo=1 時出現
NO_DEMO_WORDS = ["示範資料", "示意圖", "示範版", "虛構"]


def test_no_demo_wording_in_ui():
    files = list((ROOT / "pages").rglob("*.py")) + list((ROOT / "components").rglob("*.py"))
    hits = [(str(f.relative_to(ROOT)), s) for f in files for s in ui_strings(f)
            if any(w in s for w in NO_DEMO_WORDS) and s not in (*ui.DEMO_SOURCE_PREFIXES, "虛構")]  # 比對用字串，非畫面文字
    assert hits == []


def test_clean_source():
    assert ui.clean_source("示範資料（虛構）", True) == "店家提供"
    assert ui.clean_source("示範資料（虛構），每項過敏原均視為店家逐項標示", True) == "每項過敏原均視為店家逐項標示"
    assert ui.clean_source("示範：部分過敏原未逐項標示", True) == "部分過敏原未逐項標示"
    assert ui.clean_source("示範資料：虛構店家，用於展示下單與取餐碼流程", True) == "店家提供"
    assert ui.clean_source("外送平台菜單頁", False) == "外送平台菜單頁"
