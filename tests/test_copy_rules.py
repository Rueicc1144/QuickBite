"""文案規則（CLAUDE.md 第 3 節、system-design 第 11 章案例 7）：畫面程式碼不得出現禁用說法。"""
import ast
from pathlib import Path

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


def test_demo_label_present_in_ui():
    assert "示範資料" in ui_strings(ROOT / "components" / "ui.py")
