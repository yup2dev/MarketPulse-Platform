"""위젯 정의 · 메뉴 · 데이터 카탈로그 · 호출 게이트 — 운영 DB 테이블(user_widgets 계열 · menu_management · data_model_*)."""
import pytest
from conftest import load_reference

from MarketPulsePlatform.app import deps
from MarketPulsePlatform.app.db.orm import (MenuManagement, UserWidget, UserWidgetOption, UserWidgetParam,
                                            UserWidgetParamOption, UserWidgetScreen)

pytestmark = pytest.mark.usefixtures("reference")   # 서버에 적재해 둔 기준 데이터


def code(r):
    return r.json()["detail"]["code"]


def add_builtin(widget_id="us-10y", endpoint="/data/fred/FredSeries?symbol=DGS10", use_yn="Y", screen="/macro"):
    """기본 제공 위젯 행 (user_id NULL) — 운영 DB 에는 직접 적재한다."""
    with deps.get_app_sessions()() as db:
        db.add(UserWidget(widget_id=widget_id, user_id=None, name=widget_id, view_type="table", endpoint=endpoint,
                          source="$provider", use_yn=use_yn, sort_seq=10, size_w=6, size_h=4,
                          screens=[UserWidgetScreen(screen=screen, tab="overview", pos_x=0, pos_y=0, pos_w=6, pos_h=4)]))
        db.commit()
    deps.get_gate().invalidate()


MINE = {
    "name": "My yields", "provider": "fred", "model": "FredSeries", "view_type": "table",
    "params": [{"param_name": "symbol", "bind_type": "FIXED", "param_value": "DGS2"}],
    "fields": [{"field_name": "date"}, {"field_name": "value", "format": "number"}],
    "screens": ["/macro"],
}


def test_codes_list_widget_types(client, login):
    h = login()
    body = client.get("/api/user-widgets/codes", headers=h).json()
    assert {"table", "line", "kv"} <= {t["value"] for t in body["codes"]["VIEW_TYPE"]} and "BIND_TYPE" in body["codes"]
    assert {v["name"] for v in body["variables"]} == {"symbol", "period"}


def test_builtin_rows_are_the_definition(client, login):
    add_builtin()
    add_builtin("hidden", use_yn="N")
    rows = client.get("/api/user-widgets/builtin", headers=login()).json()["widgets"]
    ids = [w["widget_id"] for w in rows]
    assert "us-10y" in ids and "hidden" not in ids and "bt-run-summary" in ids     # 시드 위젯 + 넣은 행
    w = next(w for w in rows if w["widget_id"] == "us-10y")
    assert w["endpoint"] == "/data/fred/FredSeries?symbol=DGS10" and w["source"] == ["$provider"]
    assert w["size"] == {"w": 6, "h": 4, "minW": None, "minH": None}
    assert w["screens"] == [{"screen": "/macro", "tab": "overview", "x": 0, "y": 0, "w": 6, "h": 4}]


def test_user_widget_crud_is_private(client, login):
    a, b = login("a@example.com"), login("b@example.com")
    assert code(client.get("/api/user-widgets")) == "auth_required"
    w = client.post("/api/user-widgets", json=MINE, headers=a)
    assert w.status_code == 201
    wid = w.json()["widget_id"]
    assert [x["widget_id"] for x in client.get("/api/user-widgets", headers=a).json()["widgets"]] == [wid]
    assert client.get("/api/user-widgets", headers=b).json()["widgets"] == []

    r = client.put(f"/api/user-widgets/{wid}", json={"name": "Renamed"}, headers=a).json()
    assert r["name"] == "Renamed" and [p["param_value"] for p in r["params"]] == ["DGS2"]   # 안 보낸 것은 그대로
    assert client.put(f"/api/user-widgets/{wid}", json={"name": "x"}, headers=b).status_code == 404
    assert client.delete(f"/api/user-widgets/{wid}", headers=b).status_code == 404
    assert client.delete(f"/api/user-widgets/{wid}", headers=a).status_code == 204


@pytest.mark.parametrize("patch", [
    {"provider": "fred", "model": "Nope"},                                                     # 없는 API
    {"view_type": "nope"},                                                                     # 없는 종류
    {"params": [{"param_name": "symbol", "bind_type": "FIXED", "param_value": ""}]},          # 고정값이 비었다
    {"params": [{"param_name": "symbol", "bind_type": "VAR", "var_name": "nope"}]},           # 없는 화면 변수
])
def test_incomplete_widget_is_400(client, login, patch):
    r = client.post("/api/user-widgets", json={**MINE, **patch}, headers=login())
    assert r.status_code == 400 and code(r) == "widget_invalid"


def test_prefs_store_only_changes(client, login):
    h = login()
    assert client.get("/api/user-widgets/prefs", headers=h).json() == {"prefs": []}
    r = client.put("/api/user-widgets/prefs/us-10y", json={"use_yn": "N", "screens": ["/macro", "/stock"]}, headers=h)
    assert r.json() == {"widget_type": "us-10y", "use_yn": "N", "screens": ["/macro", "/stock"]}
    client.put("/api/user-widgets/prefs/us-10y", json={"use_yn": "Y", "screens": ["*"]}, headers=h)
    assert client.get("/api/user-widgets/prefs", headers=h).json() == {"prefs": []}             # 기본값이면 행이 없다


def test_catalog_is_synced_from_the_registry_on_startup(client, login):
    with client:                                                     # lifespan — 기동할 때 동기화
        items = client.get("/api/user-widgets/catalog", headers=login()).json()["items"]
        assert {"provider": "fred", "model": "FredSeries"}.items() <= next(
            i for i in items if (i["provider"], i["model"]) == ("fred", "FredSeries")).items()
        entry = client.get("/api/user-widgets/catalog/fred/FredSeries", headers=login()).json()
        assert [f["field_name"] for f in entry["fields"]] == ["date", "symbol", "value", "name", "unit"]
        assert code(client.get("/api/user-widgets/catalog/fred/Nope", headers=login())) == "not_found"


def test_admin_widget_types_and_broken_widgets(client, login):
    admin, user = login("boss@example.com", admin=True), login()
    t = {"type_code": "ticker", "name": "티커", "renderer": "table"}
    assert client.post("/api/admin/widget-types", json=t, headers=user).status_code == 403
    assert client.post("/api/admin/widget-types", json=t, headers=admin).status_code == 201
    assert client.put("/api/admin/widget-types/ticker", json={"use_yn": "N"}, headers=admin).json()["use_yn"] == "N"
    client.post("/api/user-widgets", json={**MINE, "view_type": "ticker"}, headers=user)
    assert code(client.delete("/api/admin/widget-types/ticker", headers=admin)) == "widget_type_in_use"

    client.post("/api/admin/data-catalog/sync", headers=admin)
    add_builtin("gone", endpoint="/data/fred/Removed")
    broken = client.get("/api/admin/data-catalog/broken-widgets", headers=admin).json()
    gone = next(w for w in broken["widgets"] if w["widget_id"] == "gone")
    assert broken["synced"] is True and gone["problems"][0]["level"] == "error"


def test_admin_sets_screen_layout(client, login):
    """대시보드 밖 화면의 기본 배치는 관리자가 DB 에 저장한다 — 빠진 위젯은 자리만 지우고, 다른 탭 위젯은 옮겨 온다."""
    admin, user = login("boss@example.com", admin=True), login()
    add_builtin("a1")
    add_builtin("a2")
    add_builtin("a3", screen="/stock")
    with deps.get_app_sessions()() as db:
        db.add(UserWidgetScreen(widget_id="a3", screen="/macro", tab="global", pos_x=0, pos_y=0, pos_w=6, pos_h=4))
        db.commit()
    body = {"screen": "/macro", "tab": "overview",
            "widgets": [{"widget_id": "a2", "x": 0, "y": 0, "w": 12, "h": 5}, {"widget_id": "a3", "x": 0, "y": 5, "w": 6, "h": 4}]}
    assert client.put("/api/admin/widget-layout", json=body, headers=user).status_code == 403
    assert client.put("/api/admin/widget-layout", json=body, headers=admin).json()["widgets"] == 2
    builtin = {w["widget_id"]: w["screens"] for w in client.get("/api/user-widgets/builtin", headers=user).json()["widgets"]}
    assert builtin["a1"] == [{"screen": "/macro", "tab": None, "x": None, "y": None, "w": None, "h": None}]
    assert builtin["a2"] == [{"screen": "/macro", "tab": "overview", "x": 0, "y": 0, "w": 12, "h": 5}]
    assert {"screen": "/macro", "tab": "overview", "x": 0, "y": 5, "w": 6, "h": 4} in builtin["a3"]
    assert any(s["screen"] == "/stock" for s in builtin["a3"])
    bad = {**body, "widgets": [{"widget_id": "nope", "x": 0, "y": 0, "w": 1, "h": 1}]}
    assert code(client.put("/api/admin/widget-layout", json=bad, headers=admin)) == "widget_layout_invalid"


def test_menu_hierarchy(client, login):
    """메뉴 = 화면 — 시드 메뉴의 주소가 화면 주소, 2단계가 탭. admin 메뉴는 관리자에게만."""
    with deps.get_app_sessions()() as db:
        db.add(MenuManagement(menu_id="old", pkg_type="MARKETPULSE", menu_name="Old", menu_level=1, menu_path="/old",
                              display_seq=9, use_yn="N"))
        db.commit()
    tree = client.get("/api/menu/hierarchy").json()["results"]
    ids = [m["menu_id"] for m in tree]
    assert ids[:2] == ["dashboard", "analysis"] and "admin" not in ids and "old" not in ids
    analysis = tree[1]
    assert analysis["menu_path"] == "/stock" and "/stock?tab=chart" in [c["menu_path"] for c in analysis["children"]]
    admin = client.get("/api/menu/hierarchy", headers=login("boss@example.com", admin=True)).json()["results"]
    assert next(m for m in admin if m["menu_id"] == "admin")["children"][0]["menu_path"] == "/admin?tab=monitor"
    assert "admin" not in [m["menu_id"] for m in client.get("/api/menu/hierarchy", headers=login()).json()["results"]]
    body = {"menu_id": "x", "menu_name": "X", "menu_level": 1, "menu_path": "/x"}
    assert client.post("/api/menu/create", json=body, headers=login()).status_code == 403
    assert client.post("/api/menu/create", json=body, headers=login("boss@example.com", admin=True)).status_code == 200

def test_gate_enforce_uses_db_widget_rows(client, login, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.setenv("WIDGET_GATE", "enforce")
    deps.reset()
    with deps.get_app_sessions()() as db:
        load_reference(db)
    h = login()
    r = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}, headers=h)
    assert r.status_code == 404 and code(r) == "api_not_registered"
    client.post("/api/user-widgets", json=MINE, headers=h)                   # 내 위젯이 생기면 허용
    assert client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}, headers=h).status_code == 200
    assert code(client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"},
                           headers=login("b@example.com"))) == "api_not_registered"   # 남의 위젯은 아니다
    add_builtin()                                                            # 기본 위젯이면 누구나
    assert client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}).status_code == 200


def test_gate_provider_slot_allows_every_provider_of_the_model(client, monkeypatch):
    monkeypatch.setenv("WIDGET_GATE", "enforce")
    deps.reset()
    add_builtin("yc", endpoint="/data/{provider}/YieldCurve")
    allowed = deps.get_gate().allowed(None)
    assert {("fred", "YieldCurve"), ("fmp", "YieldCurve")} <= allowed


def test_local_target_is_enforced_by_default(client):
    r = client.get("/api/data/yahoo/CompanyManagement", params={"symbol": "AAPL"})
    assert r.status_code == 404 and code(r) == "api_not_registered"


def test_gate_reads_choice_filled_endpoints_and_option_requests(client, monkeypatch):
    """선택지가 {이름} 자리를 채우는 경로 · 옵션의 보조 요청(extra.*)도 그 위젯의 출처다."""
    monkeypatch.setenv("WIDGET_GATE", "enforce")
    deps.reset()
    add_builtin("rate", endpoint="/data/{src}/{model}?country={country}")
    with deps.get_app_sessions()() as db:
        db.add(UserWidgetParam(widget_id="rate", param_seq=0, param_name="country", bind_type="INPUT", param_value="USA",
                               options=[UserWidgetParamOption(option_seq=0, option_value="USA", label="US",
                                                              option_params="src=fred&model=FredInterestRate"),
                                        UserWidgetParamOption(option_seq=1, option_value="KOR", label="Korea",
                                                              option_params="src=oecd&model=CountryInterestRates")]))
        db.add(UserWidgetOption(widget_id="rate", opt_name="extra.quote", opt_value="/data/yahoo/KeyMetrics?symbol={symbol}"))
        db.commit()
    deps.get_gate().invalidate()
    allowed = deps.get_gate().allowed(None)
    assert {("fred", "FredInterestRate"), ("oecd", "CountryInterestRates"), ("yahoo", "KeyMetrics")} <= allowed
    assert not any("{" in p or "{" in m for p, m in allowed)
