"""marketpulse provider — 백테스트(적재된 월별 패널) · 서버 상태(관리자 전용)."""
import random
from datetime import date

import pytest
from conftest import load_reference

pytest.importorskip("pandas")

from MarketPulsePlatform.app import deps  # noqa: E402
from MarketPulsePlatform.core.common import monitor  # noqa: E402
from MarketPulsePlatform.providers.models.marketpulse.utils import schema as s  # noqa: E402

pytestmark = pytest.mark.usefixtures("reference")   # 서버에 적재해 둔 기준 데이터


def code(r):
    return r.json()["detail"]["code"]


def month_ends(n: int) -> list[date]:
    out, y, m = [], 2022, 1
    for _ in range(n):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        out.append(date.fromordinal(nxt.toordinal() - 1))
        y, m = nxt.year, nxt.month
    return out


@pytest.fixture
def panel_db(tmp_path, monkeypatch):
    """운영처럼 데이터 · 앱 테이블이 한 SQLite 파일 — 앱 테이블을 먼저 만들고(빈 DB 일 때만) 기준 데이터 · 패널 · 프로필을 넣는다."""
    url = f"sqlite:///{tmp_path / 'mp.db'}"
    monkeypatch.setenv("APP_DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_URL", url)
    deps.reset()
    factory = deps.get_app_sessions()
    s.Base.metadata.create_all(factory.kw["bind"])
    rnd = random.Random(7)
    rows = []
    days = month_ends(24)
    for i, d in enumerate(days):
        last = i == len(days) - 1
        for k in range(40):
            sym = f"S{k:02d}"
            rows.append(s.MBS_IN_QUANT_PANEL(
                universe="sp500", base_ymd=d, stk_cd=sym, close=100 + k, fwd_ret=None if last else rnd.gauss(0.01, 0.05),
                mom_12_1=rnd.gauss(0, 1), mom_6_1=rnd.gauss(0, 1), rev_1m=rnd.gauss(0, 1), lowvol=rnd.gauss(0, 1),
                high52=rnd.gauss(0, 1), trend=rnd.gauss(0, 1), p_stack=rnd.random()))
        rows.append(s.MBS_IN_QUANT_PANEL(universe="sp500", base_ymd=d, stk_cd="^GSPC", close=4000 + i,
                                         fwd_ret=None if last else 0.008))
    rows += [s.MBS_IN_STK_PROFILE(stk_cd=f"S{k:02d}", stk_nm=f"Stock {k}", sector="Technology", market_cap=1e9 * (k + 1))
             for k in range(40)]
    with factory() as db:
        load_reference(db)
        db.add_all(rows)
        db.commit()
    yield factory


# ── 백테스트 ───────────────────────────────────────────────
def test_backtest_result_runs_a_builtin_strategy(client, login, panel_db):
    h = login()
    r = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "builtin-momentum", "months": 12}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == "marketpulse" and body["extra"]["metadata"]["panel"]["loaded"] is True
    run = body["results"][0]
    assert run["strategy_id"] == "builtin-momentum" and run["config"]["top_n"] == 30
    assert {"cagr", "sharpe", "benchmark"} <= set(run["metrics"])
    assert run["equity"] and run["trades"] and "monthly" in run and "rolling" in run and len(run["equity_view"]) <= 13
    # 같은 모델을 데이터 게이트웨이로 — 같은 결과
    g = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "builtin-momentum"}, headers=h)
    assert g.status_code == 200 and g.json()["results"][0]["metrics"] == run["metrics"]


def test_backtest_compare_runs_every_strategy(client, login, panel_db):
    rows = client.get("/api/data/marketpulse/BacktestCompare", headers=login()).json()["results"]
    ids = {r["strategy_id"] for r in rows}
    assert {"builtin-multifactor", "builtin-momentum", "builtin-ml-stack"} <= ids
    assert all(r["builtin"] for r in rows) and "strategy_pct" in rows[0]["equity"][0]


def test_backtest_needs_login_and_known_strategy(client, login, panel_db):
    assert code(client.get("/api/data/marketpulse/BacktestResult")) == "auth_required"
    r = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "nope"}, headers=login())
    assert r.status_code == 404 and code(r) == "not_found"
    r = client.get("/api/data/marketpulse/BacktestResult", params={"benchmark": "^NOPE"}, headers=login())
    assert r.status_code == 400 and code(r) == "bad_param"
    assert client.get("/api/data/marketpulse/BacktestResult", params={"cost": 500}, headers=login()).status_code == 422


def test_backtest_without_panel_is_empty_with_status(client, login, tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'empty.db'}"
    monkeypatch.setenv("APP_DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_URL", url)
    deps.reset()
    s.Base.metadata.create_all(deps.get_app_sessions().kw["bind"])
    with deps.get_app_sessions()() as db:
        load_reference(db)
    r = client.get("/api/data/marketpulse/BacktestResult", headers=login())
    assert r.status_code == 404 and code(r) == "empty_data" and r.json()["detail"]["metadata"] == {"panel": {"loaded": False}}


# ── 서버 상태 (관리자 전용) ─────────────────────────────────
def test_server_models_are_admin_only(client, login):
    user, admin = login(), login("boss@example.com", admin=True)
    for path in ("/api/data/marketpulse/ServerSummary",):
        assert code(client.get(path)) == "auth_required"
        assert client.get(path, headers=user).status_code == 403
        r = client.get(path, headers=admin)
        assert r.status_code == 200 and {"who", "rpm", "inflight"} <= {k["id"] for k in r.json()["results"]}


def test_server_endpoints_count_requests_but_not_monitor_polling(client, login):
    admin = login("boss@example.com", admin=True)
    monitor.reset_for_tests()
    client.get("/api/auth/me", headers=admin)
    client.get("/api/data/marketpulse/ServerSummary", headers=admin)
    rows = client.get("/api/data/marketpulse/ServerEndpoints", headers=admin).json()["results"]
    routes = {r["route"] for r in rows}
    assert "GET /api/auth/me" in routes
    assert not any("/api/data/marketpulse/Server" in r for r in routes)
    reqs = client.get("/api/data/marketpulse/ServerRequests", params={"kind": "slow"}, headers=admin)
    assert reqs.status_code in (200, 404)   # 느린 요청이 없으면 빈 결과(404 empty_data)


# ── 저장소 (쓰기 — 일반 경로) ──────────────────────────────
def test_strategy_crud_and_run_my_strategy(client, login, panel_db):
    h, other = login(), login("b@example.com")
    listed = client.get("/api/strategies", headers=h).json()
    assert listed["extra"]["results_metadata"]["panel"]["loaded"] is True
    assert [r["strategy_id"] for r in listed["results"]][:3] == ["builtin-ml-stack", "builtin-multifactor", "builtin-momentum"]

    body = {"name": "내 모멘텀", "score_kind": "factor", "factors": [{"factor_id": "mom_6_1", "weight": 1}], "top_n": 10}
    sid = client.post("/api/strategies", json=body, headers=h).json()["results"][0]["strategy_id"]
    run = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": sid}, headers=h).json()["results"][0]
    assert run["name"] == "내 모멘텀" and run["config"]["top_n"] == 10
    assert code(client.get("/api/data/marketpulse/BacktestResult", params={"strategy": sid}, headers=other)) == "not_found"   # 남의 전략

    assert client.put("/api/strategies/builtin-momentum", json=body, headers=h).status_code == 403
    assert code(client.post("/api/strategies", json={**body, "score_kind": "nope"}, headers=h)) == "bad_param"
    assert client.delete(f"/api/strategies/{sid}", headers=other).status_code == 404
    assert client.delete(f"/api/strategies/{sid}", headers=h).status_code == 200


def test_quant_portfolio_backtests_as_pf_prefix(client, login, panel_db):
    h = login()
    uni = client.get("/api/quant-portfolios/universe", headers=h).json()
    assert uni["extra"]["results_metadata"]["loaded"] is True and uni["results"][0]["symbol"] == "S39"   # 시가총액 큰 순
    pf = {"name": "반도체", "weighting": "equal", "items": [{"symbol": "S01"}, {"symbol": "S02"}, {"symbol": "S03"}]}
    pid = client.post("/api/quant-portfolios", json=pf, headers=h).json()["results"][0]["portfolio_id"]
    run = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": f"pf:{pid}"}, headers=h).json()["results"][0]
    assert run["strategy_id"] == f"pf:{pid}" and {x["symbol"] for x in run["holdings"]} == {"S01", "S02", "S03"}
    assert client.delete(f"/api/quant-portfolios/{pid}", headers=login("b@example.com")).status_code == 404


def test_backtest_lab_items_and_runs(client, login):
    h = login()
    item = {"kind": "variable", "name": "spread", "spec": {"expr": "a - b"}}
    iid = client.post("/api/backtest/items", json=item, headers=h).json()["results"][0]["item_id"]
    assert code(client.post("/api/backtest/items", json=item, headers=h)) == "conflict"
    assert code(client.post("/api/backtest/items", json={**item, "name": "Bad Name"}, headers=h)) == "bad_name"
    assert client.post("/api/backtest/items", json={**item, "name": "big", "spec": {"x": "y" * 30000}}, headers=h).status_code == 413
    assert [i["name"] for i in client.get("/api/backtest/items", params={"kind": "variable"}, headers=h).json()["results"]] == ["spread"]
    assert client.get("/api/backtest/items", headers=login("b@example.com")).json()["results"] == []

    assert client.get("/api/backtest/runs/latest", headers=h).json()["results"] == []
    run = {"name": "r1", "metrics": {"cagr": 0.1}, "equity": [{"date": "2026-01-31", "strategy": 1.0}]}
    rid = client.post("/api/backtest/runs", json=run, headers=h).json()["results"][0]["run_id"]
    assert client.get("/api/backtest/runs/latest", headers=h).json()["results"][0]["run_id"] == rid
    assert client.get(f"/api/backtest/runs/{rid}", headers=login("b@example.com")).status_code == 404
    assert client.delete(f"/api/backtest/runs/{rid}", headers=h).json()["extra"]["results_metadata"] == {"deleted": rid}
    assert client.delete(f"/api/backtest/items/{iid}", headers=h).status_code == 200


# ── 기본 제공 위젯 (서버에 적재한 행) ──────────────────────
def test_builtin_widgets_call_marketpulse_models(client, login, monkeypatch):
    from MarketPulsePlatform.app.db.orm import UserWidget, UserWidgetOption

    monkeypatch.setenv("WIDGET_GATE", "enforce")
    deps.reset()
    with deps.get_app_sessions()() as db:
        load_reference(db)
    admin = login("boss@example.com", admin=True)
    with deps.get_app_sessions()() as db:
        eps = {w.widget_id: w.endpoint for w in db.query(UserWidget).filter(UserWidget.user_id.is_(None))}
        slow = db.get(UserWidgetOption, ("ops-requests", "tab.slow.endpoint")).opt_value
    assert eps["bt-run-equity"].startswith("/data/marketpulse/BacktestResult?strategy={strategy}&")
    assert eps["bt-compare"].startswith("/data/marketpulse/BacktestCompare?")
    assert eps["ops-requests"] == "/data/marketpulse/ServerRequests?kind=inflight"
    assert slow == "/data/marketpulse/ServerRequests?kind=slow"
    assert eps["quant-factor-returns"] == "/data/marketpulse/QuantDataset?dataset=factor_returns&universe={universe}&strategy={strategy}"
    assert eps["quant-ranking"].startswith("/data/marketpulse/QuantRanking?")
    assert client.get("/api/data/marketpulse/ServerSummary", headers=admin).status_code == 200   # 기본 위젯 행이 게이트를 연다


def test_backtest_accepts_screen_rev_param(client, login, panel_db):
    r = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "builtin-momentum", "rev": "1733380000000"},
                   headers=login())
    assert r.status_code == 200


# ── 퀀트 대시보드 ──────────────────────────────────────────
def test_quant_dataset_and_ranking(client, login, panel_db):
    import json

    with panel_db() as db:
        db.add(s.MBS_IN_QUANT_SNAPSHOT(universe="sp500", dataset="factors", base_ymd=date(2023, 12, 29), meta=json.dumps({"months": 24}),
                                       payload=json.dumps([{"id": "mom_12_1", "name": "모멘텀", "ic": 0.03},
                                                           {"id": "composite", "name": "합성", "composite": True}])))
        db.commit()
    h = login()
    r = client.get("/api/data/marketpulse/QuantDataset", params={"dataset": "factors"}, headers=h).json()
    assert [x["id"] for x in r["results"]] == ["mom_12_1", "composite"] and r["extra"]["metadata"]["months"] == 24
    by = client.get("/api/data/marketpulse/QuantDataset", params={"dataset": "factors", "strategy": "builtin-momentum"}, headers=h).json()
    assert by["extra"]["metadata"]["strategy_id"] == "builtin-momentum" and by["results"][0]["weight"] == 100.0   # 비중은 %
    empty = client.get("/api/data/marketpulse/QuantDataset", params={"dataset": "regimes"}, headers=h)
    assert code(empty) == "empty_data" and empty.json()["detail"]["metadata"]["loaded"] is False

    rank = client.get("/api/data/marketpulse/QuantRanking", params={"strategy": "builtin-momentum", "as_of": "bad"}, headers=h).json()
    assert rank["results"][0]["rank"] == 1 and len(rank["results"]) >= 30
    assert client.get("/api/data/marketpulse/QuantRanking", params={"strategy": "nope"}, headers=h).status_code == 200   # 기본 전략으로
    assert code(client.get("/api/data/marketpulse/QuantRanking")) == "auth_required"



# ── 퀀트 기준 정보 = quant_factor_catalog 행 ───────────────
def test_quant_catalog_rows_drive_choices_and_checks(client, login, panel_db):
    h = login()
    meta = client.get("/api/strategies", headers=h).json()["extra"]["results_metadata"]
    assert [b["id"] for b in meta["benchmarks"]] == ["^GSPC", "equal", "^SOX"]
    assert "trend" in [f["id"] for f in meta["factors"]] and meta["default"] == "builtin-ml-stack"
    assert meta["universes"] == [{"id": "sp500", "name": "S&P 500"}]

    with panel_db() as db:
        q = s.QuantFactorCatalog
        db.query(q).filter(q.category == "factor", q.key == "trend").update({"use_yn": "N"})
        db.query(q).filter(q.category == "benchmark", q.key == "^GSPC").update({"use_yn": "N"})
        db.commit()
    meta = client.get("/api/strategies", headers=h).json()["extra"]["results_metadata"]
    assert "trend" not in [f["id"] for f in meta["factors"]] and meta["benchmarks"][0]["id"] == "equal"
    body = {"name": "t", "score_kind": "factor", "factors": [{"factor_id": "trend", "weight": 1}]}
    assert code(client.post("/api/strategies", json=body, headers=h)) == "bad_param"
    bad = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "builtin-momentum", "benchmark": "^GSPC"}, headers=h)
    assert code(bad) == "bad_param"
    ok = client.get("/api/data/marketpulse/BacktestResult", params={"strategy": "builtin-momentum"}, headers=h)   # 비우면 첫 벤치마크
    assert ok.status_code == 200 and ok.json()["results"][0]["metrics"]["benchmark"]["name"] == "동일 비중"


# ── 배치 모니터링 (관리자 전용 — 로컬 배치가 올린 작업 · 실행 기록) ─────────────
def test_batch_monitor_reads_jobs_runs_and_table_dates(client, login, panel_db):
    from datetime import datetime, timedelta

    now = datetime.utcnow()
    with panel_db() as db:
        db.add_all([
            s.MBS_BATCH_JOB(job="quant", name="퀀트 패널", tables="mbs_in_quant_panel,no_such_table;DROP", schedule="일요일", sort_seq=2),
            s.MBS_BATCH_JOB(job="fx", name="환율", tables="mbs_in_fx_stbd", schedule="매일", sort_seq=1),
            s.MBS_BATCH_RUN(run_id="quant-1", job="quant", status="success", started_at=now - timedelta(hours=3),
                            duration_s=12.34, rows=960, detail='{"mbs_in_quant_panel": 960}', host="pc"),
            s.MBS_BATCH_RUN(run_id="fx-1", job="fx", status="failed", started_at=now - timedelta(hours=1),
                            message="yahoo 429"),
            s.MBS_BATCH_RUN(run_id="sync-1", job="sync", status="success", started_at=now - timedelta(minutes=30)),
        ])
        db.commit()
    user, admin = login(), login("boss@example.com", admin=True)
    for model in ("BatchSummary", "BatchJobs", "BatchRuns"):
        path = f"/api/data/marketpulse/{model}"
        assert client.get(path, headers=user).status_code == 403
        assert client.get(path, headers=admin).status_code == 200

    jobs = client.get("/api/data/marketpulse/BatchJobs", headers=admin).json()["results"]
    assert [j["job"] for j in jobs] == ["fx", "quant"]                       # sort_seq 순서
    fx, quant = jobs
    assert fx["status"] == "failed" and fx["_state"] == "실패" and fx["_tone"] == "error" and fx["message"] == "yahoo 429"
    assert fx["last_success"] is None
    assert quant["status"] == "success" and quant["_tone"] == "ok" and quant["data_as_of"] == month_ends(24)[-1].isoformat()
    assert "mbs_in_quant_panel" in quant["tables"] and "no_such_table;DROP (없음)" in quant["tables"]   # 없는 이름은 SQL 에 넣지 않는다

    runs = client.get("/api/data/marketpulse/BatchRuns", params={"status": "success"}, headers=admin).json()["results"]
    assert [r["run_id"] for r in runs] == ["sync-1", "quant-1"]
    assert runs[1]["tables"] == "mbs_in_quant_panel 960" and runs[1]["duration_s"] == 12.3

    kpis = {k["id"]: k for k in client.get("/api/data/marketpulse/BatchSummary", headers=admin).json()["results"]}
    assert kpis["last"]["sub"].startswith("fx · ") and kpis["sync"]["value"] == "30분 전"
    assert kpis["failed"]["value"] == "1" and kpis["failed"]["tone"] == "error"
    assert kpis["jobs"]["value"] == "1 / 2 정상" and kpis["jobs"]["tone"] == "error"

    # 반영(sync)이 세어 둔 값이 있으면 테이블을 세지 않고 그 값을 쓴다 (큰 테이블 COUNT 는 몇 초)
    with panel_db() as db:
        db.add(s.MBS_BATCH_TABLE(table_name="mbs_in_quant_panel", latest_ymd="2099-01-31", row_count=7, updated_at=now))
        db.commit()
    quant = client.get("/api/data/marketpulse/BatchJobs", headers=admin).json()["results"][1]
    assert quant["tables"].startswith("mbs_in_quant_panel 2099-01-31 (7)") and quant["data_as_of"] == "2099-01-31"
