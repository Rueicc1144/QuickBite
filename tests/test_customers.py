import pytest

from services.customers import TERMS_VERSION, CustomerService, merge_prefs
from services.orders import OrderError


@pytest.fixture
def svc(tmp_path):
    f = tmp_path / "c.csv"
    f.write_text("email,name,user_id,password,note\ndemo@x.test,小葉,u_demo,demo-pass-1,示範\n", encoding="utf-8")
    t = [0.0]
    s = CustomerService(tmp_path / "db.sqlite", demo_csv=f, clock=lambda: t[0])
    s._t = t
    return s


def test_register_and_login(svc):
    u = svc.register("New@Example.test", "阿明", "long-enough", agree=True)
    assert u["email"] == "new@example.test" and u["user_id"].startswith("u_")
    assert svc.login("new@example.test", "long-enough")["name"] == "阿明"
    assert svc.terms_record(u["user_id"])["terms_version"] == TERMS_VERSION


@pytest.mark.parametrize("email,name,pw,agree", [
    ("bad", "a", "long-enough", True), ("a@b.test", "", "long-enough", True),
    ("a@b.test", "a", "short", True), ("a@b.test", "a", "long-enough", False),
    ("demo@x.test", "a", "long-enough", True),          # 已被示範帳號使用
])
def test_register_validation(svc, email, name, pw, agree):
    with pytest.raises(OrderError):
        svc.register(email, name, pw, agree)


def test_duplicate_email(svc):
    svc.register("a@b.test", "a", "long-enough", True)
    with pytest.raises(OrderError):
        svc.register("A@B.test", "b", "long-enough", True)


def test_demo_login_and_lockout_15_min(svc):
    assert svc.login("demo@x.test", "demo-pass-1")["user_id"] == "u_demo"
    for _ in range(5):
        with pytest.raises(OrderError):
            svc.login("demo@x.test", "nope")
    with pytest.raises(OrderError) as e:
        svc.login("demo@x.test", "demo-pass-1")
    assert e.value.code == "AUTH_ACCOUNT_LOCKED"
    svc._t[0] = 15 * 60 + 1
    assert svc.login("demo@x.test", "demo-pass-1")


def test_prefs_roundtrip(svc):
    assert svc.get_prefs("u1") is None
    svc.save_prefs("u1", {"budget": 180})
    assert svc.get_prefs("u1") == {"budget": 180}


def test_merge_never_drops_an_allergen():
    guest = {"allergens": ["crustacean"], "budget": 250, "favorites": ["M02"], "onboarded": True}
    saved = {"allergens": ["fish"], "budget": 200, "favorites": ["M01"], "onboarded": False}
    m = merge_prefs(guest, saved)
    assert set(m["allergens"]) == {"crustacean", "fish"}
    assert m["budget"] == 200 and set(m["favorites"]) == {"M01", "M02"} and m["onboarded"]
    assert merge_prefs(guest, None)["allergens"] == ["crustacean"]


def test_demo_customer_file():
    s = CustomerService(":memory:")
    assert any(u["user_id"] == "u_demo" for u in s._demo.values())
