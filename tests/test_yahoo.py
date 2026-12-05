"""Yahoo 가격 이력 — exe 쪽 extract(가짜 yfinance · change 계산) · 서버 쪽 검증."""
import asyncio
import sys
import types
from datetime import datetime

from MarketPulsePlatform.core import QueryExecutor, Registry, Target
from MarketPulsePlatform.core.query import LocalExtractor
from MarketPulsePlatform.providers.models.yahoo import yahoo_provider
from MarketPulsePlatform.providers.models.yahoo.equity_historical import YahooEquityHistoricalFetcher


class FakeFrame:
    def __init__(self, records):
        self.records = records
        self.empty = not records

    def reset_index(self):
        return self

    def to_dict(self, orient):
        assert orient == "records"
        return self.records


class Num:
    """numpy 숫자 흉내 — .item() 이 있다."""

    def __init__(self, v):
        self.v = v

    def item(self):
        return self.v


def fake_yfinance(monkeypatch, records, seen):
    class Ticker:
        def __init__(self, symbol):
            seen["symbol"] = symbol

        def history(self, **options):
            seen["options"] = options
            return FakeFrame(records)

    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=Ticker))


def test_extract_runs_yfinance_and_returns_json_rows(monkeypatch):
    """exe 에서 도는 부분 — 서버 쪽 코드 없이 make_query → run_extract."""
    seen = {}
    fake_yfinance(monkeypatch, [
        {"Date": datetime(2026, 11, 3), "Open": Num(10.0), "High": 11.0, "Low": 9.5, "Close": Num(10.5), "Volume": Num(100)},
        {"Date": datetime(2026, 11, 2), "Open": 9.0, "High": 10.0, "Low": 8.5, "Close": float("nan"), "Volume": None},
    ], seen)
    query = YahooEquityHistoricalFetcher.make_query({"symbol": "AAPL", "start_date": "2026-11-01", "adjusted": "false"})
    raw = asyncio.run(YahooEquityHistoricalFetcher.run_extract(query, None))
    assert seen == {"symbol": "AAPL", "options": {"interval": "1d", "auto_adjust": False, "actions": False, "start": "2026-11-01"}}
    assert raw[0] == {"date": "2026-11-02", "open": 9.0, "high": 10.0, "low": 8.5, "close": None, "volume": None}   # NaN → None, 날짜순
    assert raw[1] == {"date": "2026-11-03", "open": 10.0, "high": 11.0, "low": 9.5, "close": 10.5, "volume": 100}


def test_intraday_keeps_bar_time_and_passes_period(monkeypatch):
    """분봉 — 기간을 Yahoo 에 그대로 넘기고(장이 닫힌 날에도 마지막 거래일), date 에 거래소 시각을 남긴다."""
    from datetime import timedelta, timezone

    est = timezone(timedelta(hours=-5))
    seen = {}
    fake_yfinance(monkeypatch, [
        {"Datetime": datetime(2026, 12, 4, 9, 35, tzinfo=est), "Close": 101.0},
        {"Datetime": datetime(2026, 12, 4, 9, 30, tzinfo=est), "Close": 100.0},
    ], seen)
    query = YahooEquityHistoricalFetcher.make_query({"symbol": "AAPL", "period": "1D", "interval": "5m"})
    raw = asyncio.run(YahooEquityHistoricalFetcher.run_extract(query, None))
    assert seen["options"] == {"interval": "5m", "auto_adjust": True, "actions": False, "period": "1d"}
    assert [r["date"] for r in raw] == ["2026-12-04T09:30:00-05:00", "2026-12-04T09:35:00-05:00"]
    rows = YahooEquityHistoricalFetcher.transform_data(query, raw)
    assert rows[1].date == datetime(2026, 12, 4, 9, 35, tzinfo=est) and rows[1].change == 1.0


def test_end_date_is_inclusive_and_bad_period_is_rejected(monkeypatch):
    import pytest

    from MarketPulsePlatform.core import MpError

    seen = {}
    fake_yfinance(monkeypatch, [], seen)
    query = YahooEquityHistoricalFetcher.make_query({"symbol": "AAPL", "start_date": "2026-12-01", "end_date": "2026-12-04"})
    asyncio.run(YahooEquityHistoricalFetcher.run_extract(query, None))
    assert (seen["options"]["start"], seen["options"]["end"]) == ("2026-12-01", "2026-12-05")   # yfinance end 는 그날을 뺀다
    with pytest.raises(MpError):
        YahooEquityHistoricalFetcher.make_query({"symbol": "AAPL", "period": "soon"})


def test_default_period_when_no_dates(monkeypatch):
    seen = {}
    fake_yfinance(monkeypatch, [], seen)
    query = YahooEquityHistoricalFetcher.make_query({"symbol": "AAPL"})
    assert asyncio.run(YahooEquityHistoricalFetcher.run_extract(query, None)) == []
    assert seen["options"]["period"] == "1y"


def test_extract_adds_change_from_previous_valid_close(monkeypatch):
    """exe 쪽 extract 가 날짜순으로 놓고 직전 유효 종가 대비 change 를 붙인다."""
    fake_yfinance(monkeypatch, [
        {"Date": datetime(2026, 11, 4), "Close": 110.0},
        {"Date": datetime(2026, 11, 2), "Close": 100.0},
        {"Date": datetime(2026, 11, 3), "Close": float("nan")},
    ], {})
    rows = YahooEquityHistoricalFetcher.fetch_data_sync({"symbol": "AAPL"})
    assert [r.date.isoformat() for r in rows] == ["2026-11-02", "2026-11-03", "2026-11-04"]
    assert rows[0].change is None and rows[1].change is None
    assert (rows[2].change, rows[2].change_percent) == (10.0, 10.0)


def test_server_validates_rows_from_exe():
    """서버는 통로가 준 행을 검증만 한다."""

    class Bridge:
        async def call(self, user_id, provider, model, query):
            assert (provider, model, query["symbol"]) == ("yahoo", "EquityHistorical", "AAPL")
            return [{"date": "2026-11-02", "close": 100.0, "change": 1.0, "change_percent": 1.0}]

    reg = Registry()
    reg.add(yahoo_provider)
    ex = QueryExecutor(reg, extractors={Target.LOCAL: LocalExtractor(Bridge())})
    rows = asyncio.run(ex.execute("yahoo", "EquityHistorical", {"symbol": "AAPL"}, user_id="u1")).to_records()
    assert rows[0]["date"].isoformat() == "2026-11-02" and rows[0]["change"] == 1.0
