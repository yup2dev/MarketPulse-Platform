"""기준 데이터는 DB 행이다 — 서버에 직접 적재하고, 서버는 행대로 선택지를 내고 검증한다."""
import pytest
from sqlalchemy import inspect

from MarketPulsePlatform.app import deps
from MarketPulsePlatform.app.db.orm import CommonCode, DataSource


def code(r):
    return r.json()["detail"]["code"]


def test_empty_db_gets_tables_but_no_reference_rows(client):
    """빈 DB 에는 표만 만든다 — 기준 데이터는 코드가 넣지 않는다."""
    with deps.get_app_sessions()() as db:
        assert "common_codes" in inspect(db.get_bind()).get_table_names()
        assert db.query(CommonCode).count() == 0
    assert client.get("/api/menu/hierarchy").json()["results"] == []


pytestmark_reference = pytest.mark.usefixtures("reference")


@pytestmark_reference
def test_widget_codes_follow_common_code_rows(client, login):
    h = login()
    with deps.get_app_sessions()() as db:
        db.get(CommonCode, ("FIELD_FORMAT", "percent")).use_yn = "N"
        db.add(CommonCode(code_group="SCREEN_VAR", code="country", name="국가", sort_seq=99))
        db.commit()
    body = client.get("/api/user-widgets/codes", headers=h).json()
    assert "percent" not in {c["value"] for c in body["codes"]["FIELD_FORMAT"]}
    assert "country" in {v["name"] for v in body["variables"]}
    assert "SCREEN_VAR" not in body["codes"] and "CREDENTIAL_FIELD" not in body["codes"]
    assert {"table": "table", "line": "chart"}.items() <= {t["value"]: t["kind"] for t in body["codes"]["VIEW_TYPE"]}.items()

    widget = {"name": "w", "provider": "fred", "model": "FredSeries", "view_type": "table",
              "params": [{"param_name": "symbol", "bind_type": "VAR", "var_name": "country"}]}
    assert client.post("/api/user-widgets", json=widget, headers=h).status_code == 201
    bad = {**widget, "fields": [{"field_name": "value", "format": "percent"}]}
    assert code(client.post("/api/user-widgets", json=bad, headers=h)) == "widget_invalid"


@pytestmark_reference
def test_provider_info_is_the_data_sources_row(client, login):
    from MarketPulsePlatform.app.services.data_catalog import sync_catalog

    with deps.get_app_sessions()() as db:
        row = db.get(DataSource, "fred")
        row.name, row.grp = "FRED (St. Louis Fed)", "rates"
        db.commit()
        sync_catalog(db, deps.get_registry())                   # 동기화는 표시 정보를 덮지 않는다
    body = client.get("/api/providers").json()
    fred = next(p for p in body["providers"] if p["id"] == "fred")
    assert fred["name"] == "FRED (St. Louis Fed)" and fred["group"] == "rates" and "rates" in body["groups"]
    assert fred["credentials"] == [{"key": "fred_api_key", "label": "API Key"}]   # 공통 코드 CREDENTIAL_FIELD


@pytestmark_reference
def test_first_page_is_the_loaded_menu(client):
    assert client.get("/api/menu/first-page").json()["results"][0]["menu_path"] == "/"
