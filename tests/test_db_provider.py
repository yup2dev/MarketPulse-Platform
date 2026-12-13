"""db provider — 임시 SQLite 파일에 적재 테이블을 만들고 실행기 · DbExtractor 로 조회한다."""
import asyncio
import json
from datetime import date

import pytest

from MarketPulsePlatform.app.db.session import make_session_factory
from MarketPulsePlatform.core import EmptyDataError, QueryExecutor, Registry, Target
from MarketPulsePlatform.core.query import DbExtractor
from MarketPulsePlatform.providers.models.db import db_provider
from MarketPulsePlatform.providers.models.db.utils import schema as s


@pytest.fixture(scope="module")
def executor(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "marketpulse.db"
    factory = make_session_factory(f"sqlite:///{path}")
    s.Base.metadata.create_all(factory.kw["bind"])
    with factory() as db:
        db.add_all([
            s.MBS_IN_STK_STBD(stk_cd="AAPL", stk_nm="Apple", curr="USD", close_price=180, change_rate=1.5, volume=10, base_ymd=date(2026, 11, 27)),
            s.MBS_IN_STK_STBD(stk_cd="AAPL", stk_nm="Apple", curr="USD", close_price=190, change_rate=2.0, volume=20, base_ymd=date(2026, 11, 28)),
            s.MBS_IN_STK_STBD(stk_cd="005930", stk_nm="삼성전자", curr="KRW", close_price=70000, change_rate=-1.0, volume=5, base_ymd=date(2026, 11, 28)),
            s.MBS_IN_FX_STBD(fx_cd="USDKRW", base_curr="USD", quote_curr="KRW", rate=1400, change_rate=1.0, base_ymd=date(2026, 11, 28)),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="AAPL", period="1w", stk_nm="Apple", curr="USD", base_ymd=date(2026, 11, 28), close_price=190, change_rate=3.0),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="MSFT", period="1w", stk_nm="Microsoft", curr="USD", base_ymd=date(2026, 11, 28), close_price=400, change_rate=-2.0),
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="NVDA", period="1w", stk_nm="Nvidia", curr="USD", base_ymd=date(2026, 11, 28), close_price=100, change_rate=1.0,
                                    volume=7, trade_value=9e9),      # 배치가 적어 둔 값은 그대로 쓴다
            s.MBS_IN_STK_PERIOD_RTN(stk_cd="005930", period="1w", stk_nm="삼성전자", curr="KRW", base_ymd=date(2026, 11, 28), close_price=70000, change_rate=5.0),
            s.MBS_IN_STBD_MST(ticker_cd="AAPL", ticker_nm="Apple", asset_type="stock", sector="Technology", curr="USD", is_active=True, data_source="github_sp500"),
            s.MBS_IN_STBD_MST(ticker_cd="XOM", ticker_nm="Exxon", asset_type="stock", sector="Energy", curr="USD", is_active=True, data_source="github_sp500"),
            s.MBS_IN_STBD_MST(ticker_cd="005930", ticker_nm="삼성전자", asset_type="stock", exchange="KOSPI", country="KR", curr="KRW", is_active=True, data_source="krx"),
            s.MBS_IN_STBD_MST(ticker_cd="005935", ticker_nm="삼성전자우", asset_type="stock", exchange="KOSPI", country="KR", curr="KRW", is_active=True, data_source="krx"),
            s.MBS_IN_STBD_MST(ticker_cd="028260", ticker_nm="삼성물산", asset_type="stock", exchange="KOSPI", country="KR", curr="KRW", is_active=False, data_source="krx"),
            s.MBS_IN_STK_PROFILE(stk_cd="AAPL", stk_nm="Apple Inc.", sector="Technology", currency="USD", market_cap=3e12, beta=1.2),
            s.MBS_IN_FINANCIAL_METRICS(stk_cd="AAPL", roe=0.30, pe_ratio=30, base_ymd=date(2026, 9, 30)),
            s.MBS_IN_FINANCIAL_METRICS(stk_cd="AAPL", roe=0.10, pe_ratio=10, base_ymd=date(2025, 9, 30)),
            s.MBS_IN_INSTI_MST(institution_key="berk", name="Berkshire", is_active=True),
            s.MBS_IN_INSTI_PORT(institution_key="berk", id="13f_berk", name="Berkshire", total_value=100.0, num_holdings=2, period_end="2026-09-30"),
            s.MBS_IN_INSTI_PORT_HIST(institution_key="berk", period="2026-09-30", name="Berkshire"),
            s.MBS_IN_INSTI_PORT_HIST(institution_key="berk", period="2026-06-30", name="Berkshire"),
            s.MBS_IN_INSTI_HOLD(institution_key="berk", is_sold=False, seq=1, symbol="AAPL", weight=60.0),
            s.MBS_IN_INSTI_HOLD(institution_key="berk", is_sold=True, seq=1, symbol="XOM", weight=0.0),
            s.MBS_IN_QUANT_SNAPSHOT(universe="sp500", dataset="factors", base_ymd=date(2026, 11, 1),
                                    payload=json.dumps([{"factor": "mom", "ic": 0.05}]), meta=json.dumps({"months": 120})),
        ])
        db.commit()
    reg = Registry()
    reg.add(db_provider)
    return QueryExecutor(reg, extractors={Target.DB: DbExtractor(factory)})


def q(executor, model, **params):
    return asyncio.run(executor.execute("db", model, params)).to_records()


def test_quote_is_latest_row_per_symbol(executor):
    rows = {r["symbol"]: r for r in q(executor, "EquityQuote", symbol="AAPL,005930")}
    assert rows["AAPL"]["last_price"] == 190.0 and rows["AAPL"]["date"] == date(2026, 11, 28)
    assert rows["005930"]["currency"] == "KRW"


def test_fx_direct_inverse_and_same(executor):
    assert q(executor, "FxRate", base="usd", quote="krw")[0]["rate"] == 1400.0
    inv = q(executor, "FxRate", base="KRW", quote="USD")[0]
    assert inv["inverted"] is True and inv["rate"] == pytest.approx(1 / 1400) and inv["change_percent"] == pytest.approx(-0.9901, abs=1e-4)
    assert q(executor, "FxRate", base="USD", quote="USD")[0]["rate"] == 1.0


def test_ranking_filters_market_and_sorts(executor):
    rows = q(executor, "StockRanking", period="1w", market="overseas", sort_by="gainers")
    assert [r["stk_cd"] for r in rows] == ["AAPL", "NVDA"]    # 오른 종목만 (등락률 순), 원화 종목 빼고
    rows = q(executor, "StockRanking", period="1w", sort_by="losers")
    assert [r["stk_cd"] for r in rows] == ["MSFT"]


def test_ranking_trade_value_in_won_from_daily_volume(executor):
    rows = q(executor, "StockRanking", period="1w", sort_by="trade_value")
    by = {r["stk_cd"]: r for r in rows}
    assert by["AAPL"]["volume"] == 20 and by["AAPL"]["trade_value"] == 20 * 190 * 1400      # 달러 → 원 (USDKRW)
    assert by["005930"]["trade_value"] == 5 * 70000 and by["MSFT"]["volume"] is None         # 일봉 없는 종목은 비운다
    assert by["NVDA"]["volume"] == 7 and by["NVDA"]["trade_value"] == 9e9
    assert [r["stk_cd"] for r in rows][:3] == ["NVDA", "AAPL", "005930"]


def test_screener_uses_latest_metrics_and_percent(executor):
    rows = q(executor, "EquityScreener", roe_min=20)
    assert [r["symbol"] for r in rows] == ["AAPL"] and rows[0]["roe"] == pytest.approx(30.0) and rows[0]["name"] == "Apple Inc."
    assert q(executor, "EquityScreener", sector="energy")[0]["symbol"] == "XOM"


def test_index_members(executor):
    assert {r["symbol"] for r in q(executor, "IndexConstituents", symbol="SP500")} == {"AAPL", "XOM"}


def test_holdings_and_summary(executor):
    h = q(executor, "InstitutionalHoldings", institution_key="berk")[0]
    assert h["total_value"] == 100.0 and h["available_periods"] == ["2026-09-30", "2026-06-30"]
    assert [x["symbol"] for x in h["stocks"]] == ["AAPL"] and [x["symbol"] for x in h["sold_positions"]] == ["XOM"]
    assert q(executor, "InstitutionalHoldings", institution_key="berk", summary_only=True)[0]["stocks"] == []
    summary = q(executor, "InstitutionsSummary")
    assert summary[0]["name"] == "Berkshire" and summary[0]["stocks"] == []
    with pytest.raises(EmptyDataError):
        q(executor, "InstitutionalHoldings", institution_key="nobody")


def test_quant_snapshot_metadata(executor):
    res = asyncio.run(executor.execute("db", "QuantSnapshot", {"dataset": "factors"}))
    assert res.to_records() == [{"factor": "mom", "ic": 0.05}]
    assert res.extra["metadata"] == {"universe": "sp500", "loaded": True, "months": 120, "as_of": "2026-11-01"}
    with pytest.raises(EmptyDataError) as exc:
        asyncio.run(executor.execute("db", "QuantSnapshot", {"dataset": "signals"}))
    assert exc.value.detail["metadata"]["loaded"] is False     # 적재 전 — 화면이 '적재 전' 을 구분할 수 있다


def test_db_target_without_database_url_is_503():
    reg = Registry()
    reg.add(db_provider)
    with pytest.raises(Exception) as exc:
        asyncio.run(QueryExecutor(reg).execute("db", "EquityQuote", {"symbol": "AAPL"}))
    assert getattr(exc.value, "code", None) == "db_unavailable"


def test_equity_search_code_and_name(executor):
    assert [r["symbol"] for r in q(executor, "EquitySearch", query="삼성")] == ["005930", "005935"]   # 이름으로 · 비활성은 빼고
    rows = q(executor, "EquitySearch", query="005930")
    assert [(r["symbol"], r["name"], r["exchange"], r["currency"], r["country"]) for r in rows] == [("005930", "삼성전자", "KOSPI", "KRW", "KR")]
    assert [r["symbol"] for r in q(executor, "EquitySearch", query="aapl")] == ["AAPL"]              # 대소문자 무관
    with pytest.raises(EmptyDataError):
        q(executor, "EquitySearch", query="삼성", country="US")
    assert q(executor, "EquitySearch", query="삼성", limit=1)[0]["symbol"] == "005930"
