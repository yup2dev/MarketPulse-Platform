"""관심종목 · 포트폴리오 · 알림 · 스크리너 — 운영처럼 앱 · 데이터 테이블이 한 SQLite 파일."""
from datetime import date, timedelta

import pytest

from MarketPulsePlatform.app import deps
from MarketPulsePlatform.providers.models.db.utils import schema as s

D1, D2 = date(2026, 12, 10), date(2026, 12, 11)


@pytest.fixture
def data_db(tmp_path, monkeypatch):
    path = tmp_path / "data.db"
    monkeypatch.setenv("APP_DATABASE_URL", f"sqlite:///{path}")   # 운영처럼 앱 · 데이터 테이블이 한 파일
    deps.reset()
    factory = deps.get_app_sessions()
    s.Base.metadata.create_all(factory.kw["bind"])
    with factory() as db:
        db.add_all([
            s.MBS_IN_STBD_MST(ticker_cd="AAPL", ticker_nm="Apple", asset_type="stock", sector="Technology", curr="USD", is_active=True),
            s.MBS_IN_STBD_MST(ticker_cd="005930", ticker_nm="삼성전자", asset_type="stock", sector="Technology", exchange="KOSPI",
                              curr="KRW", is_active=True),
            s.MBS_IN_STBD_MST(ticker_cd="000660", ticker_nm="SK하이닉스", asset_type="stock", sector="Technology", exchange="KOSPI",
                              curr="KRW", is_active=True),
            s.MBS_IN_STK_STBD(stk_cd="AAPL", stk_nm="Apple", curr="USD", close_price=100, change_rate=1.0, base_ymd=D1),
            s.MBS_IN_STK_STBD(stk_cd="AAPL", stk_nm="Apple", curr="USD", close_price=110, change_rate=10.0, base_ymd=D2),
            s.MBS_IN_STK_STBD(stk_cd="005930", stk_nm="삼성전자", curr="KRW", close_price=70000, change_rate=0.0, base_ymd=D1),
            s.MBS_IN_STK_STBD(stk_cd="005930", stk_nm="삼성전자", curr="KRW", close_price=63000, change_rate=-10.0, base_ymd=D2),
            s.MBS_IN_FX_STBD(fx_cd="USDKRW", base_curr="USD", quote_curr="KRW", rate=1400, base_ymd=D1),
            s.MBS_IN_FX_STBD(fx_cd="USDKRW", base_curr="USD", quote_curr="KRW", rate=1500, base_ymd=D2),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="005930", period="1d", curr="KRW", base_ymd=D2, close_price=63000, change_rate=-10.0, trade_value=9e12),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="005930", period="1mo", curr="KRW", base_ymd=D2, close_price=63000, change_rate=25.0),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="000660", period="1d", curr="KRW", base_ymd=D2, close_price=200000, change_rate=3.0, trade_value=5e12),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="000660", period="1mo", curr="KRW", base_ymd=D2, close_price=200000, change_rate=5.0),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="AAPL", period="1d", curr="USD", base_ymd=D2, close_price=110, change_rate=10.0, trade_value=1e13),
        ])
        db.commit()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    deps.reset()
    yield factory
    deps.reset()


@pytest.fixture
def auth(client, login, data_db):
    return login()


# ── 관심종목 ────────────────────────────────────────────────
def test_watchlist_quick_add_creates_default_and_quotes(client, auth):
    r = client.post("/api/watchlist/quick-add", json={"ticker_cd": "005930.ks"}, headers=auth)
    assert r.status_code == 200 and r.json()["results"][0]["ticker_cd"] == "005930"
    client.post("/api/watchlist/quick-add", json={"ticker_cd": "aapl"}, headers=auth)
    client.post("/api/watchlist/quick-add", json={"ticker_cd": "AAPL"}, headers=auth)          # 이미 있음 — 그대로
    assert client.get("/api/watchlist/my-tickers", headers=auth).json()["results"] == ["005930", "AAPL"]
    lists = client.get("/api/watchlist", headers=auth).json()["results"]
    assert [(w["name"], w["count"]) for w in lists] == [("관심종목", 2)]
    items = client.get(f"/api/watchlist/{lists[0]['watchlist_id']}/items", headers=auth).json()["results"]
    assert [(i["symbol"], i["name"], i["price"], i["change_pct"]) for i in items] == [
        ("005930", "삼성전자", 63000.0, -10.0), ("AAPL", "Apple", 110.0, 10.0)]
    assert client.post("/api/watchlist/quick-add", json={"ticker_cd": "NOPE"}, headers=auth).status_code == 404
    client.delete("/api/watchlist/quick-remove/AAPL", headers=auth)
    assert client.get("/api/watchlist/my-tickers", headers=auth).json()["results"] == ["005930"]


def test_watchlist_groups_items_reorder_and_isolation(client, auth, login):
    wid = client.post("/api/watchlist", json={"name": "반도체"}, headers=auth).json()["results"][0]["watchlist_id"]
    assert client.post("/api/watchlist", json={"name": "반도체"}, headers=auth).status_code == 409
    for code in ("005930", "000660"):
        assert client.post(f"/api/watchlist/{wid}/items", json={"ticker_cd": code}, headers=auth).status_code == 200
    assert client.post(f"/api/watchlist/{wid}/items", json={"ticker_cd": "005930"}, headers=auth).status_code == 409
    r = client.put(f"/api/watchlist/{wid}/items/reorder", json={"ticker_orders": [
        {"ticker_cd": "000660", "sort_order": 0}, {"ticker_cd": "005930", "sort_order": 1}]}, headers=auth)
    assert r.json()["results"] == ["000660", "005930"]
    other = login("b@example.com")
    assert client.get(f"/api/watchlist/{wid}/items", headers=other).status_code == 404     # 남의 묶음
    assert client.delete(f"/api/watchlist/{wid}/items/005930", headers=auth).status_code == 200
    assert client.delete(f"/api/watchlist/{wid}", headers=auth).status_code == 200
    assert client.get("/api/watchlist", headers=auth).json()["results"] == []


# ── 포트폴리오 ──────────────────────────────────────────────
def _tx(code, kind, qty, price, day="2026-12-01", **kw):
    return {"ticker_cd": code, "transaction_type": kind, "quantity": qty, "price": price, "transaction_date": day, **kw}


def _read(client, headers, model, pid=None, **params):
    """읽기 모델 — /api/data/marketpulse/Portfolio<model>."""
    r = client.get(f"/api/data/marketpulse/Portfolio{model}", params={"portfolio": pid, **params} if pid else params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_portfolio_holdings_average_cost_realized_and_fx(client, auth):
    pid = client.post("/api/user-portfolio/portfolios", json={"name": "내 계좌", "currency": "KRW"},
                      headers=auth).json()["results"][0]["portfolio_id"]
    base = f"/api/user-portfolio/portfolios/{pid}"
    for body in (_tx("005930", "BUY", 10, 60000, commission=1000), _tx("005930", "BUY", 10, 70000, "2026-12-02"),
                 _tx("005930", "SELL", 5, 80000, "2026-12-03"), _tx("AAPL", "buy", 2, 100, "2026-12-04")):
        assert client.post(f"{base}/transactions", json=body, headers=auth).status_code == 200, body
    assert client.post(f"{base}/transactions", json=_tx("AAPL", "SELL", 3, 100, "2026-12-05"), headers=auth).json()["detail"]["code"] == "oversell"

    rows = {r["symbol"]: r for r in _read(client, auth, "Holdings", pid)["results"]}
    sam = rows["005930"]
    avg = (10 * 60000 + 1000 + 10 * 70000) / 20
    assert sam["quantity"] == 15 and sam["avg_cost"] == pytest.approx(avg)
    assert sam["realized_pnl"] == pytest.approx((80000 - avg) * 5)
    assert sam["market_value"] == 15 * 63000 and rows["AAPL"]["market_value"] == 220

    summary = _read(client, auth, "Summary", pid)["results"][0]
    assert summary["total_value"] == pytest.approx(15 * 63000 + 220 * 1500)                  # 달러는 마지막 환율(1500)로
    assert summary["total_cost"] == pytest.approx(15 * avg + 200 * 1500)
    assert summary["realized_pnl"] == pytest.approx((80000 - avg) * 5)
    assert summary["price_date"] == D2.isoformat() and summary["missing_fx"] == []
    assert rows["AAPL"]["base_value"] == 220 * 1500 and rows["AAPL"]["base_currency"] == "KRW"
    alloc = {by: _read(client, auth, "Allocation", pid, by=by)["results"] for by in ("currency", "holding")}
    assert {a["label"] for a in alloc["currency"]} == {"KRW", "USD"} and sum(a["weight"] for a in alloc["holding"]) == pytest.approx(100)

    txs = _read(client, auth, "Transactions", pid)["results"]
    assert [t["transaction_type"] for t in txs] == ["BUY", "SELL", "BUY", "BUY"] and txs[0]["name"] == "Apple" and txs[0]["_type"] == "매수"
    # 첫 매수를 지우면 나중 매도(5주)는 둘째 매수(10주) 안이라 괜찮다
    first = txs[-1]["transaction_id"]
    assert client.delete(f"{base}/transactions/{first}", headers=auth).status_code == 200
    assert {r["symbol"]: r["quantity"] for r in _read(client, auth, "Holdings", pid)["results"]}["005930"] == 5


def test_portfolio_performance_and_price_at_date(client, auth):
    pid = client.post("/api/user-portfolio/portfolios", json={"name": "P", "currency": "USD"}, headers=auth).json()["results"][0]["portfolio_id"]
    client.post(f"/api/user-portfolio/portfolios/{pid}/transactions", json=_tx("AAPL", "BUY", 1, 90, D1.isoformat()), headers=auth)
    series = _read(client, auth, "Performance", pid, period="ALL")["results"]
    assert sorted((p["date"], p["value"], p["cost"]) for p in series) == [(D1.isoformat(), 100.0, 90.0), (D2.isoformat(), 110.0, 90.0)]
    r = client.get(f"/api/user-portfolio/price-at-date?ticker=AAPL&date={(D2 + timedelta(days=3)).isoformat()}", headers=auth)
    assert r.json()["results"] == {"ticker_cd": "AAPL", "date": D2.isoformat(), "price": 110.0}


def test_portfolio_performance_benchmark_and_stats(client, auth, data_db):
    with data_db() as db:   # 벤치마크 SPY: 400 → 420 (+5%)
        db.add_all([s.MBS_IN_STK_STBD(stk_cd="SPY", stk_nm="SPY", curr="USD", close_price=400, base_ymd=D1),
                    s.MBS_IN_STK_STBD(stk_cd="SPY", stk_nm="SPY", curr="USD", close_price=420, base_ymd=D2)])
        db.commit()
    pid = client.post("/api/user-portfolio/portfolios", json={"name": "P", "currency": "USD"}, headers=auth).json()["results"][0]["portfolio_id"]
    client.post(f"/api/user-portfolio/portfolios/{pid}/transactions", json=_tx("AAPL", "BUY", 1, 90, D1.isoformat()), headers=auth)
    body = _read(client, auth, "Performance", pid, period="ALL")
    meta = body["extra"]["metadata"]
    assert meta["benchmark"] == "SPY" and meta["benchmark_name"] == "SPY"
    assert sorted((r["twr_pct"], r["bench_pct"]) for r in body["results"]) == [(0.0, 0.0), (10.0, 5.0)]   # AAPL 100 → 110
    stats = meta["stats"]
    assert (stats["return_pct"], stats["benchmark_pct"], stats["excess_pct"], stats["max_drawdown_pct"]) == (10.0, 5.0, 5.0, 0.0)
    none = _read(client, auth, "Performance", pid, period="ALL", benchmark="none")
    assert none["extra"]["metadata"]["benchmark"] is None and none["results"][-1]["bench_pct"] is None


def test_portfolio_models_default_empty_and_isolation(client, auth, login):
    """id 를 비우면 기본 포트폴리오, 없으면 empty_data, 남의 것은 404, 로그인 안 하면 401."""
    url = "/api/data/marketpulse/PortfolioSummary"
    r = client.get(url, headers=auth)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "empty_data"
    first = client.post("/api/user-portfolio/portfolios", json={"name": "A"}, headers=auth).json()["results"][0]["portfolio_id"]
    client.post("/api/user-portfolio/portfolios", json={"name": "B"}, headers=auth)
    assert _read(client, auth, "Summary")["results"][0]["portfolio_id"] == first
    r = client.get("/api/data/marketpulse/PortfolioHoldings", params={"portfolio": first}, headers=auth)
    assert r.json()["detail"]["code"] == "empty_data"                                  # 거래가 없다
    other = login("other@example.com")
    for model in ("Summary", "Holdings", "Allocation", "Performance", "Transactions"):
        r = client.get(f"/api/data/marketpulse/Portfolio{model}", params={"portfolio": first}, headers=other)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found", model
    client.cookies.clear()
    assert client.get(url).status_code == 401


def test_drawdown_follows_the_return_peak():
    from MarketPulsePlatform.providers.models.marketpulse.utils import portfolio as calc

    d = [date(2026, 1, i) for i in (2, 3, 4)]
    txs = [{"ticker_cd": "X", "transaction_type": "BUY", "quantity": 1, "price": 100, "transaction_date": d[0]}]
    rows = calc.performance(txs, {"X": [(d[0], 100.0), (d[1], 125.0), (d[2], 100.0)]}, {"X": "USD"}, {}, "USD", d[0])
    assert [r["drawdown_pct"] for r in rows] == [0.0, 0.0, -20.0]


def test_twr_ignores_added_money():
    """더 사서 가치가 늘어도 수익이 아니다 — 가격 변화만 수익률에 들어간다."""
    from MarketPulsePlatform.providers.models.marketpulse.utils import portfolio as calc

    d1, d2, d3 = date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4)
    txs = [{"ticker_cd": "X", "transaction_type": "BUY", "quantity": 1, "price": 100, "transaction_date": d1},
           {"ticker_cd": "X", "transaction_type": "BUY", "quantity": 9, "price": 100, "transaction_date": d2}]
    closes = {"X": [(d1, 100.0), (d2, 100.0), (d3, 90.0)]}
    rows = calc.performance(txs, closes, {"X": "USD"}, {}, "USD", d1)
    assert [r["value"] for r in rows] == [100.0, 1000.0, 900.0]          # 가치는 10배로 늘었다가
    assert [r["twr_pct"] for r in rows] == [0.0, 0.0, -10.0]             # 수익률은 가격만큼 (−10%)
    stats = calc.risk_stats(rows)
    assert stats["return_pct"] == -10.0 and stats["max_drawdown_pct"] == -10.0 and stats["benchmark_pct"] is None


# ── 알림 ────────────────────────────────────────────────────
def test_alerts_fire_once_and_unread(client, auth):
    def make(code, cond, v):
        return client.post("/api/alerts/", json={"ticker_cd": code, "condition_type": cond, "threshold_value": v}, headers=auth).json()["results"][0]

    up = make("AAPL", "price_above", 105)
    down = make("005930", "change_down", 5)
    quiet = make("005930", "price_above", 100000)
    assert up["met_now"] and "105" in up["condition_text"]
    listed = client.get("/api/alerts", headers=auth).json()
    assert len(listed["extra"]["fired"]) == 2
    state = {a["alert_id"]: (a["is_active"], a["trigger_count"]) for a in listed["results"]}
    assert state[up["alert_id"]] == (False, 1) and state[down["alert_id"]] == (False, 1) and state[quiet["alert_id"]] == (True, 0)
    assert client.get("/api/alerts", headers=auth).json()["extra"]["fired"] == []           # 꺼져서 다시 울리지 않는다
    assert client.get("/api/alerts/unread", headers=auth).json()["results"]["unread"] == 2
    hist = client.get("/api/alerts/history", headers=auth).json()["results"]
    assert {h["ticker_cd"] for h in hist} == {"AAPL", "005930"} and "삼성전자" in next(h for h in hist if h["ticker_cd"] == "005930")["message"]
    client.post("/api/alerts/history/read", headers=auth)
    assert client.get("/api/alerts/unread", headers=auth).json()["results"]["unread"] == 0
    assert client.post(f"/api/alerts/{up['alert_id']}/toggle", headers=auth).json()["results"][0]["is_active"] is True
    assert client.post(f"/api/alerts/{quiet['alert_id']}/test", headers=auth).json()["results"]["met"] is False
    assert client.delete(f"/api/alerts/{up['alert_id']}", headers=auth).status_code == 200


# ── 스크리너 ────────────────────────────────────────────────
def test_screener_filters_sort_presets_and_saved(client, auth):
    r = client.post("/api/screener/screen", json={"filters": {"market": "domestic", "return_1m_min": 10, "junk": 1}}, headers=auth).json()
    assert [x["symbol"] for x in r["results"]] == ["005930"] and r["extra"]["filters"] == {"market": "domestic", "return_1m_min": 10.0, "limit": 100}
    r = client.post("/api/screener/screen", json={"filters": {"market": "domestic", "sort_by": "change_1d"}}, headers=auth).json()
    assert [x["symbol"] for x in r["results"]] == ["000660", "005930"]
    r = client.post("/api/screener/screen", json={"filters": {}}, headers=auth).json()            # 기본 = 거래대금 큰 순
    assert [x["symbol"] for x in r["results"]] == ["AAPL", "005930", "000660"] and r["results"][0]["price"] == 110

    from MarketPulsePlatform.app.db.orm import QuantFactorCatalog
    with deps.get_app_sessions()() as db:
        db.add(QuantFactorCatalog(key="kr_momentum", name="KR momentum", name_ko="국내 모멘텀", category="screen",
                                  params='{"market": "domestic", "return_1m_min": 10}', sort_order=1))
        db.commit()
    assert client.get("/api/screener/presets", headers=auth).json()["results"][0]["name"] == "국내 모멘텀"
    assert [x["symbol"] for x in client.post("/api/screener/presets/kr_momentum/run", headers=auth).json()["results"]] == ["005930"]

    sid = client.post("/api/screener/save", json={"name": "급등", "filters": {"change_1d_min": 5}}, headers=auth).json()["results"][0]["screener_id"]
    assert client.post("/api/screener/save", json={"name": "급등", "filters": {}}, headers=auth).status_code == 409
    assert [x["symbol"] for x in client.post(f"/api/screener/saved/{sid}/run", headers=auth).json()["results"]] == ["AAPL"]
    assert client.get("/api/screener/sectors", headers=auth).json()["results"] == ["Technology"]
    assert client.delete(f"/api/screener/saved/{sid}", headers=auth).status_code == 200


# ── 배치 상태 알림 (관리자) ──────────────────────────────────
def test_batch_health_alerts_admins_once(client, login, data_db):
    from datetime import datetime

    from MarketPulsePlatform.app.services import batch_health
    from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_BATCH_RUN

    admin, user = login("admin@example.com", admin=True), login("u@example.com")
    now = datetime(2026, 12, 20, 3, 0)
    MBS_BATCH_RUN.__table__.create(data_db.kw["bind"])
    with data_db() as db:
        db.add_all([
            MBS_BATCH_RUN(run_id="sync-1", job="sync", status="success", started_at=datetime(2026, 12, 18, 22, 0),
                          finished_at=datetime(2026, 12, 18, 22, 5)),
            MBS_BATCH_RUN(run_id="stock_daily-1", job="stock_daily", status="failed", started_at=datetime(2026, 12, 19, 22, 30),
                          message="yahoo rate limit"),
            MBS_BATCH_RUN(run_id="fx-old", job="fx", status="failed", started_at=datetime(2026, 12, 1)),   # 48시간 밖
        ])
        db.commit()

    with deps.get_app_sessions()() as app_db, data_db() as db:
        fired = batch_health.check(app_db, db, stale_hours=24, now=now)
        assert len(fired) == 2                                      # 실패 1 + 멈춤 1, 관리자 한 명
        assert batch_health.check(app_db, db, stale_hours=24, now=now) == []   # 같은 일은 다시 안 알린다

    assert client.get("/api/alerts/unread", headers=admin).json()["results"]["unread"] == 2
    msgs = [h["message"] for h in client.get("/api/alerts/history", headers=admin).json()["results"]]
    assert any("stock_daily" in m and "yahoo rate limit" in m for m in msgs) and any("24시간" in m for m in msgs)
    assert client.get("/api/alerts", headers=admin).json()["results"] == []        # 시스템 알림은 목록에 없다
    assert client.get("/api/alerts/unread", headers=user).json()["results"]["unread"] == 0


# ── Copilot · MCP 도구 (성과 · 알림) ─────────────────────────
def test_copilot_performance_and_alert_tools(client, auth):
    import asyncio
    import json

    from MarketPulsePlatform.app.services import copilot as svc
    from MarketPulsePlatform.core.query import CommandContext

    me = client.get("/api/auth/me", headers=auth).json()
    user_id = me.get("user_id") or me.get("user", {}).get("user_id")
    pid = client.post("/api/user-portfolio/portfolios", json={"name": "미국", "currency": "USD"}, headers=auth).json()["results"][0]["portfolio_id"]
    client.post(f"/api/user-portfolio/portfolios/{pid}/transactions", json=_tx("AAPL", "BUY", 1, 90, D1.isoformat()), headers=auth)
    client.post("/api/alerts/", json={"ticker_cd": "AAPL", "condition_type": "price_above", "threshold_value": 500}, headers=auth)
    ctx = CommandContext(executor=None, user_id=user_id)

    text, err, _ = asyncio.run(svc.run_tool("my_portfolio_performance", {"portfolio": "미국", "period": "ALL", "benchmark": "none"}, ctx))
    body = json.loads(text)
    assert not err and body["portfolio"] == "미국" and body["stats"]["return_pct"] == 10.0 and body["rows"][-1]["twr_pct"] == 10.0
    text, err, _ = asyncio.run(svc.run_tool("my_portfolio_performance", {"portfolio": "없음"}, ctx))
    assert "없습니다" in json.loads(text)["error"] and json.loads(text)["portfolios"] == ["미국"]

    text, err, _ = asyncio.run(svc.run_tool("my_alerts", {}, ctx))
    alerts = json.loads(text)["alerts"]
    assert not err and alerts[0]["symbol"] == "AAPL" and alerts[0]["active"] is True and "500" in alerts[0]["condition"]
    assert asyncio.run(svc.run_tool("my_alerts", {}, CommandContext(executor=None, user_id=None)))[1] is True


# ── 메모 ────────────────────────────────────────────────────
def test_notes_crud_filter_and_isolation(client, login):
    me, other = login("me@example.com"), login("other@example.com")
    a = client.post("/api/notes", json={"ticker_cd": "005930.KS", "title": "실적", "content": "HBM 비중 확인"}, headers=me).json()["results"][0]
    b = client.post("/api/notes", json={"content": "금리 인하 시나리오", "pinned": True, "color": "blue"}, headers=me).json()["results"][0]
    assert a["ticker_cd"] == "005930" and b["ticker_cd"] is None
    assert [n["note_id"] for n in client.get("/api/notes", headers=me).json()["results"]] == [b["note_id"], a["note_id"]]   # 고정 먼저
    assert [n["note_id"] for n in client.get("/api/notes?ticker_cd=005930", headers=me).json()["results"]] == [a["note_id"]]
    assert [n["note_id"] for n in client.get("/api/notes?q=hbm", headers=me).json()["results"]] == [a["note_id"]]
    up = client.put(f"/api/notes/{a['note_id']}", json={"ticker_cd": "", "pinned": True}, headers=me).json()["results"][0]
    assert up["ticker_cd"] is None and up["pinned"] is True and up["content"] == "HBM 비중 확인"
    assert client.get("/api/notes", headers=other).json()["results"] == []
    assert client.put(f"/api/notes/{a['note_id']}", json={"content": "x"}, headers=other).status_code == 404
    assert client.post("/api/notes", json={"content": "", "color": "default"}, headers=me).status_code in (400, 422)
    assert client.delete(f"/api/notes/{a['note_id']}", headers=me).status_code == 200
    assert len(client.get("/api/notes", headers=me).json()["results"]) == 1
