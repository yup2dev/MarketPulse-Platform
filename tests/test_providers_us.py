"""미국 · 해외 provider — HTTP 는 가짜로 (네트워크 없음)."""
import asyncio

import pytest

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core import MpError, QueryExecutor, Registry


def run(coro):
    return asyncio.run(coro)


def execute(provider, model, params, credentials=None):
    reg = Registry()
    reg.add(provider)
    return run(QueryExecutor(reg).execute(provider.name, model, params, credentials))


def fake_http(monkeypatch, handler, kind="json"):
    """kind: json · text — 가짜로 바꿀 http 함수."""
    calls = []

    async def fake(url, **kw):
        calls.append((url, kw))
        return handler(url, kw)

    monkeypatch.setattr(http, "amake_json_request" if kind == "json" else "amake_text_request", fake)
    return calls


# ── NASDAQ Trader ─────────────────────────────────────────
NASDAQ_LISTED = """Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust|G|N|N|100|Y|N
ZXZZT|Test Issue|G|Y|N|100|N|N
File Creation Time: 1202202612:00|||||||"""
OTHER_LISTED = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
IBM|International Business Machines|N|IBM|N|100|N|IBM
SPY|SPDR S&P 500 ETF|P|SPY|Y|100|N|SPY
File Creation Time: 1202202612:00||||||"""


def test_nasdaqtrader_stock_and_etf(monkeypatch):
    from MarketPulsePlatform.providers.models.nasdaqtrader import nasdaqtrader_provider

    calls = fake_http(monkeypatch, lambda url, kw: NASDAQ_LISTED if url.endswith("nasdaqlisted.txt") else OTHER_LISTED, kind="text")
    rows = execute(nasdaqtrader_provider, "StockList", {"market": "nasdaq"}).to_records()
    assert [r["ticker_cd"] for r in rows] == ["AAPL"]                         # ETF · 시험 종목은 빠진다
    assert rows[0]["exchange"] == "NASDAQ" and rows[0]["curr"] == "USD" and calls[0][0].endswith("nasdaqlisted.txt")
    assert [r["ticker_cd"] for r in execute(nasdaqtrader_provider, "StockList", {"market": "NYSE"}).to_records()] == ["IBM"]
    etf = execute(nasdaqtrader_provider, "StockList", {"market": "NYSE_ARCA", "asset_class": "etf"}).to_records()
    assert etf[0]["ticker_cd"] == "SPY" and etf[0]["asset_type"] == "etf" and etf[0]["exchange"] == "NYSE ARCA"
    with pytest.raises(MpError) as exc:
        execute(nasdaqtrader_provider, "StockList", {"market": "KOSPI"})
    assert exc.value.status_code == 422


# ── 소셜 ──────────────────────────────────────────────────
def test_social_stocktwits_without_reddit_key(monkeypatch):
    from MarketPulsePlatform.providers.models.social import social_provider

    fake_http(monkeypatch, lambda url, kw: {"messages": [
        {"id": 1, "body": "to the moon", "created_at": "2026-12-01T10:00:00Z", "user": {"username": "a"},
         "entities": {"sentiment": {"basic": "Bullish"}}},
        {"id": 2, "body": "meh", "created_at": "2026-12-01T11:00:00Z", "user": {"username": "b"}, "entities": {}},
    ]})
    res = execute(social_provider, "StockSentiment", {"symbol": "aapl"})
    rows = res.to_records()
    assert [(r["source"], r["sentiment"], r["author"]) for r in rows] == [("stocktwits", "bullish", "a"), ("stocktwits", None, "b")]
    assert rows[0]["symbol"] == "AAPL" and rows[0]["url"] == "https://stocktwits.com/message/1"
    assert "Reddit" in res.warnings[0].message


def test_social_reddit_with_key(monkeypatch):
    from MarketPulsePlatform.providers.models.social import social_provider

    def handler(url, kw):
        if "stocktwits" in url:
            return {"messages": []}
        if url.endswith("access_token"):
            assert kw["form_body"] == {"grant_type": "client_credentials"} and kw["headers"]["Authorization"].startswith("Basic ")
            return {"access_token": "T"}
        assert kw["headers"]["Authorization"] == "bearer T"
        return {"data": {"children": [{"data": {"title": "AAPL earnings", "author": "c", "permalink": "/r/x/1",
                                                "created_utc": 1764583200, "score": 5, "num_comments": 2}}]}}

    calls = fake_http(monkeypatch, handler)
    rows = execute(social_provider, "StockSentiment", {"symbol": "AAPL"},
                   {"social_reddit_client_id": "id", "social_reddit_client_secret": "s"}).to_records()
    assert len(rows) == 3 and {r["subreddit"] for r in rows} == {"stocks", "investing", "wallstreetbets"}
    assert rows[0]["url"] == "https://www.reddit.com/r/x/1" and rows[0]["score"] == 5
    assert sum(1 for url, _ in calls if "oauth.reddit.com" in url) == 3


# ── Nasdaq 캘린더 ──────────────────────────────────────────
def test_nasdaq_economic_calendar_days_and_country(monkeypatch):
    from MarketPulsePlatform.providers.models.nasdaq import nasdaq_provider

    def handler(url, kw):
        assert kw["headers"]["User-Agent"]
        if kw["params"]["date"] == "2026-12-02":
            return {"data": None}                                             # 데이터 없는 날
        return {"data": {"rows": [
            {"gmt": "13:30", "country": "United States", "eventName": "Nonfarm Payrolls", "actual": "&nbsp;", "consensus": "150K",
             "previous": "120K"},
            {"gmt": "09:00", "country": "Germany", "eventName": "Ifo Business Climate", "actual": "88", "consensus": "", "previous": "87"},
        ]}}

    calls = fake_http(monkeypatch, handler)
    rows = execute(nasdaq_provider, "EconomicCalendar", {"start_date": "2026-12-01", "end_date": "2026-12-02", "country": "united"}).to_records()
    assert [c[1]["params"]["date"] for c in calls] == ["2026-12-01", "2026-12-02"]
    assert len(rows) == 1 and rows[0]["event"] == "Nonfarm Payrolls" and rows[0]["importance"] == "high"
    assert rows[0]["actual"] is None and rows[0]["consensus"] == "150K"
    with pytest.raises(MpError) as exc:
        execute(nasdaq_provider, "EconomicCalendar", {"start_date": "2026-01-01", "end_date": "2026-03-01"})
    assert exc.value.status_code == 422                                       # 31일 넘음


def test_nasdaq_earnings_calendar_parses_money_and_time(monkeypatch):
    from MarketPulsePlatform.providers.models.nasdaq import nasdaq_provider

    fake_http(monkeypatch, lambda url, kw: {"data": {"rows": [
        {"symbol": "AAPL", "name": "Apple", "marketCap": "$3,000,000,000", "fiscalQuarterEnding": "Sep/2025", "epsForecast": "$1.60",
         "noOfEsts": "12", "lastYearRptDt": "10/31/2024", "lastYearEPS": "($0.12)", "time": "time-after-hours"},
    ]}})
    row = execute(nasdaq_provider, "CalendarEarnings", {"start_date": "2026-12-01"}).to_records()[0]
    assert (row["symbol"], row["eps_consensus"], row["reporting_time"], row["num_estimates"]) == ("AAPL", 1.6, "amc", 12)
    assert row["market_cap"] == 3e9 and row["last_year_eps"] == -0.12 and str(row["last_year_report_date"]) == "2024-10-31"


# ── FRED 지표 · 묶음 · 수익률 곡선 ─────────────────────────────
@pytest.fixture
def fred_fast(monkeypatch):
    import MarketPulsePlatform.providers.models.fred.utils.helpers as fh

    monkeypatch.setattr(fh, "SLOT_SECONDS", 0)


def fred_obs(*pairs):
    return {"observations": [{"date": d, "value": v} for d, v in pairs]}


def test_fred_indicator_attaches_units_columns(monkeypatch, fred_fast):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    def handler(url, kw):
        p = kw["params"]
        assert p["series_id"] == "CPILFESL" and p["observation_start"] == "2026-01-01"
        if p.get("units") == "pch":
            return fred_obs(("2026-02-01", "0.3"))
        if p.get("units") == "pc1":
            raise UpstreamErrorForTest("units 실패")
        return fred_obs(("2026-01-01", "320.1"), ("2026-02-01", "321.0"), ("2026-03-01", "."))

    fake_http(monkeypatch, handler)
    res = execute(fred_provider, "ConsumerPriceIndex", {"category": "Core", "start_date": "2026-01-01"}, {"fred_api_key": "k"})
    rows = res.to_records()
    assert [(str(r["date"]), r["value"], r["change_month"], r["change_year"]) for r in rows] == [
        ("2026-01-01", 320.1, None, None), ("2026-02-01", 321.0, 0.3, None)]
    assert rows[0]["country"] == "US" and rows[0]["category"] == "core" and rows[0]["series_id"] == "CPILFESL"
    assert "change_year" in res.warnings[0].message


class UpstreamErrorForTest(MpError):
    status_code = 502


def test_fred_indicator_rejects_bad_category_and_country():
    from MarketPulsePlatform.providers.models.fred import fred_provider

    for params in ({"category": "nope"}, {"country": "japan"}):
        with pytest.raises(MpError) as exc:
            execute(fred_provider, "ConsumerPriceIndex", params, {"fred_api_key": "k"})
        assert exc.value.status_code == 422


def test_fred_snapshot_bundle_merges_and_marks_missing(monkeypatch, fred_fast):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    def handler(url, kw):
        p = kw["params"]
        assert p["sort_order"] == "desc" and p["observation_end"] == "2026-11-30"
        if p["series_id"] == "DGS10":
            raise UpstreamErrorForTest("down")
        return fred_obs(("2026-11-28", "17.5" if p["series_id"] == "VIXCLS" else "3.1"))

    fake_http(monkeypatch, handler)
    res = execute(fred_provider, "MarketSentiment", {"date": "2026-11-30"}, {"fred_api_key": "k"})
    assert res.to_records() == [{"date": __import__("datetime").date(2026, 11, 28), "vix": 17.5, "hy_spread": 3.1, "treasury_10y": None}]
    assert set(res.extra["metadata"]["missing"]) == {"treasury_10y"} and "treasury_10y" in res.warnings[0].message


def test_fred_bundle_required_column_failure_is_error(monkeypatch, fred_fast):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    def handler(url, kw):
        if kw["params"]["series_id"] == "A191RL1Q225SBEA":
            raise UpstreamErrorForTest("gdp down")
        return fred_obs(("2026-09-01", "2.0"))

    fake_http(monkeypatch, handler)
    with pytest.raises(MpError, match="gdp down"):
        execute(fred_provider, "EconomicRegime", {}, {"fred_api_key": "k"})


def test_fred_history_bundle_uses_range(monkeypatch, fred_fast):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    calls = fake_http(monkeypatch, lambda url, kw: fred_obs(("2026-01-01", "1"), ("2026-02-01", "2")))
    rows = execute(fred_provider, "FredRealRates", {"start_date": "2026-01-01", "end_date": "2026-02-28"}, {"fred_api_key": "k"}).to_records()
    assert len(rows) == 2 and rows[1]["real_10y"] == 2.0 and len(calls) == 6
    assert all(c[1]["params"]["observation_end"] == "2026-02-28" and "limit" not in c[1]["params"] for c in calls)


def test_fred_yield_curve_one_row_per_maturity(monkeypatch, fred_fast):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    def handler(url, kw):
        p = kw["params"]
        assert p["limit"] == 1 and p["observation_end"] == "2026-11-30"
        return fred_obs(("2026-11-28", "4.0" if p["series_id"] == "DGS10" else "3.0"))

    fake_http(monkeypatch, handler)
    rows = execute(fred_provider, "YieldCurve", {"date": "2026-11-30"}, {"fred_api_key": "k"}).to_records()
    assert [r["maturity"] for r in rows] == ["1m", "3m", "6m", "1y", "2y", "3y", "5y", "7y", "10y", "20y", "30y"]
    ten = next(r for r in rows if r["maturity"] == "10y")
    assert ten["rate"] == 4.0 and ten["maturity_years"] == 10 and ten["series_id"] == "DGS10"


# ── Polygon ─────────────────────────────────────────────────
POLY_KEY = {"polygon_api_key": "P"}


def test_polygon_news_pages_with_next_url(monkeypatch):
    from MarketPulsePlatform.providers.models.polygon import polygon_provider

    def handler(url, kw):
        assert kw["params"]["apiKey"] == "P"
        if "cursor" in url:
            return {"status": "OK", "results": [{"title": "B", "published_utc": "2026-12-01T09:00:00Z", "tickers": ["MSFT"]}]}
        assert kw["params"]["ticker.any_of"] == "AAPL,MSFT" and kw["params"]["published_utc.gte"] == "2026-11-01"
        return {"status": "OK", "next_url": "https://api.polygon.io/v2/reference/news?cursor=x",
                "results": [{"title": "A", "published_utc": "2026-12-01T10:00:00Z", "article_url": "u", "publisher": {"name": "Reuters"},
                             "tickers": ["AAPL"], "insights": [{"ticker": "AAPL", "sentiment": "positive"}]},
                            {"title": "", "published_utc": "2026-12-01T10:00:00Z"}]}

    calls = fake_http(monkeypatch, handler)
    rows = execute(polygon_provider, "CompanyNews", {"symbol": "aapl,msft", "start_date": "2026-11-01", "limit": 5}, POLY_KEY).to_records()
    assert [r["title"] for r in rows] == ["A", "B"] and len(calls) == 2
    assert rows[0]["source"] == "Reuters" and rows[0]["symbols"] == "AAPL" and rows[0]["sentiment"] == "AAPL:positive"


def test_polygon_eps_and_error_status(monkeypatch):
    from MarketPulsePlatform.providers.models.polygon import polygon_provider

    fake_http(monkeypatch, lambda url, kw: {"status": "OK", "results": [
        {"end_date": "2025-06-30", "filing_date": "2025-08-01", "fiscal_period": "Q3", "fiscal_year": "2025",
         "financials": {"income_statement": {"basic_earnings_per_share": {"value": 1.57}, "diluted_earnings_per_share": {"value": 1.56},
                                             "revenues": {"value": 9.4e10}}}}]})
    row = execute(polygon_provider, "HistoricalEps", {"symbol": "AAPL"}, POLY_KEY).to_records()[0]
    assert (row["fiscal_period"], row["fiscal_year"], row["eps_actual"], row["eps_diluted"], row["revenue"]) == ("Q3", 2025, 1.57, 1.56, 9.4e10)
    fake_http(monkeypatch, lambda url, kw: {"status": "ERROR", "error": "bad key"})
    with pytest.raises(MpError, match="bad key"):
        execute(polygon_provider, "HistoricalEps", {"symbol": "AAPL"}, POLY_KEY)


def test_polygon_options_short_interest_indicators(monkeypatch):
    from MarketPulsePlatform.providers.models.polygon import polygon_provider

    def handler(url, kw):
        if "/snapshot/options/" in url:
            assert url.endswith("/AAPL") and kw["params"]["expiration_date"] == "2026-12-19"
            return {"status": "OK", "results": [{"details": {"ticker": "O:AAPL261219C00200000", "contract_type": "call",
                                                             "expiration_date": "2026-12-19", "strike_price": 200},
                                                 "day": {"close": 5.1, "volume": 300}, "last_quote": {"bid": 5.0, "ask": 5.2},
                                                 "greeks": {"delta": 0.5}, "implied_volatility": 0.3, "open_interest": 1200}]}
        if "short-interest" in url:
            return {"status": "OK", "results": [{"ticker": "AAPL", "settlement_date": "2026-11-14", "short_interest": 1e8, "days_to_cover": 1.5}]}
        assert "/indicators/macd/AAPL" in url and "window" not in kw["params"]
        return {"status": "OK", "results": {"values": [{"timestamp": 1764547200000, "value": 1.2, "signal": 1.0, "histogram": 0.2}]}}

    fake_http(monkeypatch, handler)
    opt = execute(polygon_provider, "OptionsChains", {"symbol": "aapl", "expiration": "2026-12-19"}, POLY_KEY).to_records()[0]
    assert (opt["option_type"], opt["strike"], opt["bid"], opt["delta"], opt["open_interest"]) == ("call", 200.0, 5.0, 0.5, 1200.0)
    si = execute(polygon_provider, "EquityShortInterest", {"symbol": "AAPL"}, POLY_KEY).to_records()[0]
    assert si["short_interest"] == 1e8 and str(si["settlement_date"]) == "2026-11-14"
    macd = execute(polygon_provider, "TechnicalIndicators", {"symbol": "AAPL", "indicator": "macd"}, POLY_KEY).to_records()[0]
    assert (macd["value"], macd["signal"], macd["histogram"]) == (1.2, 1.0, 0.2) and macd["date"].year == 2025


def test_polygon_orderbook_groups_quotes_and_falls_back(monkeypatch):
    from MarketPulsePlatform.providers.models.polygon import polygon_provider

    fake_http(monkeypatch, lambda url, kw: {"status": "OK", "results": [
        {"bid_price": 100.01, "bid_size": 3, "ask_price": 100.03, "ask_size": 2},
        {"bid_price": 100.01, "bid_size": 5, "ask_price": 100.04, "ask_size": 1},
        {"bid_price": 100.00, "bid_size": 1, "ask_price": 100.03, "ask_size": 4}]})
    rows = execute(polygon_provider, "Orderbook", {"symbol": "AAPL", "depth": 2}, POLY_KEY).to_records()
    assert [(r["side"], r["level"], r["price"], r["size"]) for r in rows] == [
        ("bid", 1, 100.01, 5.0), ("bid", 2, 100.0, 1.0), ("ask", 1, 100.03, 4.0), ("ask", 2, 100.04, 1.0)]

    def fallback(url, kw):
        if "/v3/quotes/" in url:
            return {"status": "OK", "results": []}
        return {"status": "OK", "ticker": {"lastQuote": {"p": 99.9, "s": 7, "P": 100.1, "S": 8}}}

    fake_http(monkeypatch, fallback)
    rows = execute(polygon_provider, "Orderbook", {"symbol": "AAPL"}, POLY_KEY).to_records()
    assert [(r["side"], r["price"], r["source"]) for r in rows] == [("bid", 99.9, "snapshot"), ("ask", 100.1, "snapshot")]


# ── FMP ─────────────────────────────────────────────────────
FMP_KEY = {"fmp_api_key": "F"}


def test_fmp_quote_profile_and_error(monkeypatch):
    from MarketPulsePlatform.providers.models.fmp import fmp_provider

    def handler(url, kw):
        assert kw["params"]["apikey"] == "F"
        if url.endswith("/batch-quote"):
            assert kw["params"]["symbols"] == "AAPL,MSFT"
            return [{"symbol": "AAPL", "name": "Apple", "price": 190.5, "changePercentage": 1.2, "volume": 1000, "marketCap": 3e12}]
        return [{"symbol": kw["params"]["symbol"], "companyName": "Apple Inc.", "ceo": "Tim Cook", "fullTimeEmployees": "160000",
                 "sector": "Technology", "ipoDate": "1980-12-12"}]

    fake_http(monkeypatch, handler)
    quote = execute(fmp_provider, "EquityQuote", {"symbol": "aapl, msft"}, FMP_KEY).to_records()[0]
    assert (quote["last_price"], quote["change_percent"], quote["volume"], quote["market_cap"]) == (190.5, 1.2, 1000, 3e12)
    prof = execute(fmp_provider, "EquityInfo", {"symbol": "AAPL"}, FMP_KEY).to_records()[0]
    assert (prof["name"], prof["employees"], str(prof["ipo_date"])) == ("Apple Inc.", 160000, "1980-12-12")
    fake_http(monkeypatch, lambda url, kw: {"Error Message": "Invalid API KEY. Please retry"})
    with pytest.raises(MpError) as exc:
        execute(fmp_provider, "EquityQuote", {"symbol": "AAPL"}, FMP_KEY)
    assert exc.value.status_code == 401


def test_fmp_statements_long_and_financials(monkeypatch):
    from MarketPulsePlatform.providers.models.fmp import fmp_provider

    def handler(url, kw):
        assert kw["params"]["period"] == "quarter" and kw["params"]["limit"] == 1
        return [{"date": "2025-06-28", "symbol": "AAPL", "reportedCurrency": "USD", "fiscalYear": "2025", "period": "Q3",
                 "revenue": 9.4e10, "netIncome": 2.3e10, "link": "x"}]

    fake_http(monkeypatch, handler)
    rows = execute(fmp_provider, "IncomeStatement", {"symbol": "aapl", "period": "quarter", "limit": 1}, FMP_KEY).to_records()
    assert {(r["line_item"], r["value"]) for r in rows} == {("revenue", 9.4e10), ("netIncome", 2.3e10)}
    assert rows[0]["fiscal_period"] == "Q3" and rows[0]["currency"] == "USD"
    stmts = {r["statement"] for r in execute(fmp_provider, "Financials", {"symbol": "AAPL", "period": "quarter", "limit": 1}, FMP_KEY).to_records()}
    assert stmts == {"income", "balance", "cash_flow"}


def test_fmp_analyst_segments_search_movers(monkeypatch):
    from MarketPulsePlatform.providers.models.fmp import fmp_provider

    def handler(url, kw):
        path = url.rsplit("/", 1)[1]
        return {
            "analyst-estimates": [{"symbol": "AAPL", "date": "2026-09-27", "epsAvg": 8.2, "revenueAvg": 4.4e11, "numAnalystsEps": 20}],
            "grades-historical": [{"symbol": "AAPL", "date": "2026-11-01", "analystRatingsStrongBuy": 10, "analystRatingsBuy": 20,
                                   "analystRatingsHold": 8, "analystRatingsSell": 1, "analystRatingsStrongSell": 0}],
            "grades": [{"symbol": "AAPL", "date": "2026-11-20", "gradingCompany": "MS", "previousGrade": "Hold", "newGrade": "Buy",
                        "action": "upgrade"}],
            "revenue-product-segmentation": [{"symbol": "AAPL", "date": "2025-09-27", "fiscalYear": 2025, "period": "FY",
                                              "data": {"iPhone": 2.0e11, "Mac": 3.0e10}}],
            "search-symbol": [{"symbol": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ", "currency": "USD"}],
            "biggest-gainers": [{"symbol": "XYZ", "name": "Xyz", "price": 10, "change": 2, "changesPercentage": 25}] * 3,
        }[path]

    fake_http(monkeypatch, handler)
    est = execute(fmp_provider, "AnalystEstimates", {"symbol": "AAPL"}, FMP_KEY).to_records()[0]
    assert (est["period"], est["eps_avg"], est["num_analysts"]) == ("2026-09-27", 8.2, 20)
    rec = execute(fmp_provider, "AnalystRecommendations", {"symbol": "AAPL"}, FMP_KEY).to_records()[0]
    assert (rec["strong_buy"], rec["buy"], rec["hold"]) == (10, 20, 8)
    rating = execute(fmp_provider, "AnalystRatings", {"symbol": "AAPL"}, FMP_KEY).to_records()[0]
    assert (rating["firm"], rating["from_grade"], rating["to_grade"], rating["action"]) == ("MS", "Hold", "Buy", "upgrade")
    segs = execute(fmp_provider, "RevenueSegments", {"symbol": "AAPL"}, FMP_KEY).to_records()
    assert {(s["segment"], s["revenue"]) for s in segs} == {("iPhone", 2.0e11), ("Mac", 3.0e10)}
    assert execute(fmp_provider, "EquitySearch", {"query": "appl"}, FMP_KEY).to_records()[0]["symbol"] == "AAPL"
    gainers = execute(fmp_provider, "EquityGainers", {"limit": 2}, FMP_KEY).to_records()
    assert len(gainers) == 2 and gainers[0]["change_percent"] == 25.0


def test_fmp_index_members_and_treasury_curve(monkeypatch):
    from MarketPulsePlatform.providers.models.fmp import fmp_provider

    def handler(url, kw):
        if url.endswith("sp500-constituent"):
            return [{"symbol": "AAPL", "name": "Apple", "sector": "IT", "dateFirstAdded": "1982-11-30"}]
        assert kw["params"]["to"] == "2026-11-30" and kw["params"]["from"] == "2026-11-20"
        return [{"date": "2026-11-27", "month3": 4.3, "year10": 4.1}, {"date": "2026-11-28", "month3": 4.31, "year2": 3.9, "year10": 4.2}]

    fake_http(monkeypatch, handler)
    members = execute(fmp_provider, "IndexConstituents", {"symbol": "SP500"}, FMP_KEY).to_records()
    assert members[0]["symbol"] == "AAPL" and str(members[0]["date_first_added"]) == "1982-11-30"
    with pytest.raises(MpError) as exc:
        execute(fmp_provider, "IndexConstituents", {"symbol": "kospi"}, FMP_KEY)
    assert exc.value.status_code == 422
    curve = execute(fmp_provider, "YieldCurve", {"date": "2026-11-30"}, FMP_KEY).to_records()
    assert [(c["maturity"], c["rate"]) for c in curve] == [("3m", 4.31), ("2y", 3.9), ("10y", 4.2)]
    assert str(curve[0]["date"]) == "2026-11-28"


# ── Alpha Vantage ────────────────────────────────────────────
AV_KEY = {"alphavantage_api_key": "A"}


def test_alphavantage_quote_history_profile(monkeypatch):
    from MarketPulsePlatform.providers.models.alphavantage import alphavantage_provider

    def handler(url, kw):
        p = kw["params"]
        assert p["apikey"] == "A"
        if p["function"] == "GLOBAL_QUOTE":
            return {"Global Quote": {"01. symbol": p["symbol"], "05. price": "190.50", "06. volume": "1000",
                                     "10. change percent": "1.2000%", "07. latest trading day": "2026-11-28"}}
        if p["function"] == "TIME_SERIES_WEEKLY":
            return {"Weekly Time Series": {"2026-11-28": {"1. open": "1", "2. high": "2", "3. low": "0.5", "4. close": "1.5", "5. volume": "9"},
                                           "2026-11-21": {"1. open": "1", "2. high": "2", "3. low": "0.5", "4. close": "1.4", "5. volume": "8"}}}
        return {"Symbol": "AAPL", "Name": "Apple Inc", "Sector": "TECHNOLOGY", "PERatio": "30.1", "DividendYield": "None", "Country": "USA"}

    fake_http(monkeypatch, handler)
    quotes = execute(alphavantage_provider, "EquityQuote", {"symbol": "aapl,msft"}, AV_KEY).to_records()
    assert [(q["symbol"], q["last_price"], q["change_percent"], q["volume"]) for q in quotes] == [("AAPL", 190.5, 1.2, 1000), ("MSFT", 190.5, 1.2, 1000)]
    hist = execute(alphavantage_provider, "EquityTimeseries", {"symbol": "AAPL", "interval": "1wk", "start_date": "2026-11-22"}, AV_KEY).to_records()
    assert [(str(h["date"]), h["close"]) for h in hist] == [("2026-11-28", 1.5)]
    prof = execute(alphavantage_provider, "EquityInfo", {"symbol": "AAPL"}, AV_KEY).to_records()[0]
    assert (prof["name"], prof["pe_ratio"], prof["dividend_yield"]) == ("Apple Inc", 30.1, None)


def test_alphavantage_fx_crypto_and_limits(monkeypatch):
    from MarketPulsePlatform.providers.models.alphavantage import alphavantage_provider

    def handler(url, kw):
        p = kw["params"]
        if p["function"] == "CURRENCY_EXCHANGE_RATE":
            return {"Realtime Currency Exchange Rate": {"5. Exchange Rate": "1400.5", "6. Last Refreshed": "2026-12-01 10:00:00", "8. Bid Price": "1400.4"}}
        if p["function"] == "FX_DAILY":
            return {"Time Series FX (Daily)": {"2026-11-27": {"1. open": "1.05", "4. close": "1.06"}, "2026-11-28": {"4. close": "1.07"},
                                               "2026-12-01": {"4. close": "1.08"}}}
        return {"Time Series (Digital Currency Daily)": {"2026-11-30": {"1. open": "90000", "4. close": "91000", "5. volume": "12.5"}}}

    fake_http(monkeypatch, handler)
    now = execute(alphavantage_provider, "ForexRates", {"base": "usd", "quote": "krw"}, AV_KEY).to_records()[0]
    assert (now["base_currency"], now["counter_currency"], now["rate"], now["bid"], str(now["date"])) == ("USD", "KRW", 1400.5, 1400.4, "2026-12-01")
    then = execute(alphavantage_provider, "ForexRates", {"base": "EUR", "quote": "USD", "date": "2026-11-29"}, AV_KEY).to_records()[0]
    assert (str(then["date"]), then["rate"]) == ("2026-11-28", 1.07)
    hist = execute(alphavantage_provider, "CurrencyHistorical", {"base": "EUR", "quote": "USD", "end_date": "2026-11-28"}, AV_KEY).to_records()
    assert [h["close"] for h in hist] == [1.06, 1.07] and "volume" not in hist[0]
    btc = execute(alphavantage_provider, "CryptoHistorical", {"symbol": "btc"}, AV_KEY).to_records()[0]
    assert (btc["close"], btc["volume"]) == (91000.0, 12.5)
    fake_http(monkeypatch, lambda url, kw: {"Note": "Thank you for using Alpha Vantage! Our standard API rate limit is 25 requests per day."})
    with pytest.raises(MpError) as exc:
        execute(alphavantage_provider, "CryptoHistorical", {"symbol": "BTC"}, AV_KEY)
    assert exc.value.status_code == 429


# ── Tiingo · BLS · EIA · WSJ ─────────────────────────────────
def test_tiingo_price_history(monkeypatch):
    from MarketPulsePlatform.providers.models.tiingo import tiingo_provider

    def handler(url, kw):
        assert url.endswith("/daily/aapl/prices") and kw["params"]["resampleFreq"] == "weekly" and kw["params"]["token"] == "T"
        return [{"date": "2026-11-28T00:00:00.000Z", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 100, "adjClose": 1.4,
                 "divCash": 0.0, "splitFactor": 1.0}]

    fake_http(monkeypatch, handler)
    row = execute(tiingo_provider, "EquityHistorical", {"symbol": "AAPL", "interval": "1wk"}, {"tiingo_api_key": "T"}).to_records()[0]
    assert (str(row["date"]), row["close"], row["volume"], row["adj_close"]) == ("2026-11-28", 1.5, 100, 1.4)


def test_bls_series_periods_and_year_chunks(monkeypatch):
    from MarketPulsePlatform.providers.models.bls import bls_provider

    def handler(url, kw):
        body = kw["json_body"]
        assert kw["method"] == "POST" and body["seriesid"] == ["CUUR0000SA0"]
        return {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [{"seriesID": "CUUR0000SA0", "catalog": {"series_title": "CPI"},
                "data": [{"year": body["startyear"], "period": "M02", "value": "310.3", "footnotes": [{"text": "preliminary"}]},
                         {"year": body["startyear"], "period": "M13", "value": "309"}]}]}}

    calls = fake_http(monkeypatch, handler)
    rows = execute(bls_provider, "BlsSeries", {"symbol": "cuur0000sa0", "start_date": "2000-01-01", "end_date": "2025-12-31"},
                   {"bls_api_key": "K"}).to_records()
    assert [(c[1]["json_body"]["startyear"], c[1]["json_body"]["endyear"]) for c in calls] == [("2000", "2019"), ("2020", "2025")]
    assert all(c[0].endswith("/v2/timeseries/data/") and c[1]["json_body"]["registrationkey"] == "K" for c in calls)
    assert [(str(r["date"]), r["value"], r["name"], r["preliminary"]) for r in rows] == [
        ("2000-02-01", 310.3, "CPI", True), ("2020-02-01", 310.3, "CPI", True)]          # M13(연평균)은 빠진다
    fake_http(monkeypatch, lambda url, kw: {"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold"]})
    with pytest.raises(MpError, match="daily threshold"):
        execute(bls_provider, "BlsSeries", {"symbol": "X"})


def test_bls_series_search_filters_surveys(monkeypatch):
    from MarketPulsePlatform.providers.models.bls import bls_provider

    fake_http(monkeypatch, lambda url, kw: {"Results": {"survey": [
        {"survey_abbreviation": "CU", "survey_name": "Consumer Price Index - All Urban Consumers"},
        {"survey_abbreviation": "LN", "survey_name": "Labor Force Statistics"}]}})
    assert [r["symbol"] for r in execute(bls_provider, "BlsSearch", {"query": "price"}).to_records()] == ["CU"]


def test_eia_series_and_category_models(monkeypatch):
    from MarketPulsePlatform.providers.models.eia import eia_provider

    def handler(url, kw):
        assert kw["params"]["api_key"] == "E"
        sid = url.rsplit("/", 1)[1]
        period = "2026-11-21" if sid.startswith("PET") else "2026-11"
        return {"response": {"data": [{"period": period, "value": 430000, "series-description": f"desc {sid}", "units": "Thousand Barrels"},
                                      {"period": "2020-01", "value": None}]}}

    fake_http(monkeypatch, handler)
    rows = execute(eia_provider, "EiaSeries", {"symbol": "pet.wcestus1.w", "start_date": "2026-01-01"}, {"eia_api_key": "E"}).to_records()
    assert [(str(r["date"]), r["symbol"], r["value"], r["unit"]) for r in rows] == [("2026-11-21", "PET.WCESTUS1.W", 430000.0, "Thousand Barrels")]
    psr = execute(eia_provider, "PetroleumStatusReport", {"category": "crude_stocks,refinery_utilization", "start_date": "2026-01-01"},
                  {"eia_api_key": "E"}).to_records()
    assert [(r["category"], r["symbol"]) for r in psr] == [("crude_stocks", "PET.WCESTUS1.W"), ("refinery_utilization", "PET.WPULEUS3.W")]
    steo = execute(eia_provider, "ShortTermEnergyOutlook", {"category": "brent_price", "start_date": "2026-01-01"}, {"eia_api_key": "E"}).to_records()
    assert str(steo[0]["date"]) == "2026-11-01" and steo[0]["symbol"] == "STEO.BREPUUS.M"
    with pytest.raises(MpError) as exc:
        execute(eia_provider, "PetroleumStatusReport", {"category": "nope"}, {"eia_api_key": "E"})
    assert exc.value.status_code == 422


def test_wsj_etf_movers(monkeypatch):
    import json
    from MarketPulsePlatform.providers.models.wsj import wsj_provider

    def handler(url, kw):
        assert json.loads(kw["params"]["id"])["etfMover"] == "laggards" and kw["params"]["type"] == "mdc_etfmovers"
        return {"data": {"instruments": [{"ticker": "SQQQ", "name": "ProShares", "lastPrice": "10.5", "priceChange": "-1.2",
                                          "percentChange": "-10.25%", "volume": "1,000"}, {"name": "no ticker"}]}}

    fake_http(monkeypatch, handler)
    row = execute(wsj_provider, "ETFLosers", {"limit": 5}).to_records()
    assert len(row) == 1 and (row[0]["symbol"], row[0]["price"], row[0]["change_percent"], row[0]["volume"]) == ("SQQQ", 10.5, -10.25, 1000.0)


# ── OECD (CSV · 키는 2026-12-02 실제 API 로 확인) ──────────────────
OECD_CSV = """STRUCTURE,STRUCTURE_ID,REF_AREA,Reference area,MEASURE,ADJUSTMENT,TIME_PERIOD,OBS_VALUE
DATAFLOW,X,USA,United States,LI,NOR,2026-09,100.1
DATAFLOW,X,USA,United States,LI,AA,2026-09,100.5
DATAFLOW,X,USA,United States,LI,AA,2026-10,100.9
DATAFLOW,X,KOR,Korea,LI,AA,2026-Q3,99.0
DATAFLOW,X,KOR,Korea,LI,AA,2026-10,
"""


def test_oecd_cli_prefers_amplitude_adjusted_and_parses_periods(monkeypatch):
    from MarketPulsePlatform.providers.models.oecd import oecd_provider

    calls = fake_http(monkeypatch, lambda url, kw: OECD_CSV, kind="text")
    rows = execute(oecd_provider, "CompositeLeadingIndicator", {"country": "usa, korea", "start_date": "2026-09-15"}).to_records()
    assert ",DSD_STES@DF_CLI,4.1/USA+KOR.M.LI.IX._Z..IX._Z.H" in calls[0][0] and calls[0][1]["params"]["startPeriod"] == "2026-09"
    assert [(r["country"], str(r["date"]), r["value"]) for r in rows] == [
        ("KOR", "2026-07-01", 99.0), ("USA", "2026-09-01", 100.5), ("USA", "2026-10-01", 100.9)]     # NOR 는 빠지고 빈 값도 빠진다


def test_oecd_variants_and_404(monkeypatch):
    import MarketPulsePlatform.core.common.http as http
    from MarketPulsePlatform.providers.models.oecd import oecd_provider

    calls = fake_http(monkeypatch, lambda url, kw: "REF_AREA,TIME_PERIOD,OBS_VALUE\nUSA,2026-09,3.7\n", kind="text")
    row = execute(oecd_provider, "ConsumerPriceIndex", {"transform": "mom"}).to_records()[0]
    assert calls[0][0].endswith("/USA.M.N.CPI.PC._T.N.G1") and row["unit"] == "전월 대비 (%)"
    execute(oecd_provider, "GdpForecast", {"start_date": "2026-05-01"})
    assert calls[1][0].endswith(",DSD_EO@DF_EO,1.5/USA.GDPV_ANNPCT.A") and calls[1][1]["params"]["startPeriod"] == "2026"
    with pytest.raises(MpError) as exc:
        execute(oecd_provider, "CountryInterestRates", {"duration": "weekly"})
    assert exc.value.status_code == 422

    async def not_found(url, **kw):
        raise http.HttpStatusError("HTTP 404: NoRecordsFound", upstream_status=404)

    monkeypatch.setattr(http, "amake_text_request", not_found)
    with pytest.raises(MpError) as exc:
        execute(oecd_provider, "HousePriceIndex", {"country": "XXX"})
    assert exc.value.status_code == 404          # 데이터 없음 → 빈 결과 → 404 empty


# ── SEC EDGAR ─────────────────────────────────────────────
SEC_TICKERS = {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
               "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "Berkshire Hathaway"}}


def sec_fact(start, end, val, fy, fp, form, filed):
    out = {"end": end, "val": val, "fy": fy, "fp": fp, "form": form, "filed": filed}
    return {**out, "start": start} if start else out


SEC_FACTS = {"cik": 320193, "facts": {"us-gaap": {
    # 매출: 예전 해는 Revenues, 최근 해는 RevenueFromContract… — 기간마다 값이 있는 첫 태그
    "Revenues": {"units": {"USD": [
        sec_fact("2023-10-01", "2024-09-28", 380.0, 2024, "FY", "10-K", "2024-11-01"),
        sec_fact("2023-10-01", "2024-09-28", 391.0, 2025, "FY", "10-K", "2025-10-31"),      # 다음 해 비교 칸 — 값은 정정, 표기는 처음 것
    ]}},
    "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
        sec_fact("2024-09-29", "2025-09-27", 400.0, 2025, "FY", "10-K", "2025-10-31"),
        sec_fact("2024-09-29", "2024-12-28", 120.0, 2025, "Q1", "10-Q", "2025-01-31"),
    ]}},
    "NetIncomeLoss": {"units": {"USD": [sec_fact("2024-09-29", "2025-09-27", 100.0, 2025, "FY", "10-K", "2025-10-31"),
                                        sec_fact("2024-09-29", "2025-09-27", 99.0, 2025, "FY", "8-K", "2025-10-30")]}},  # 8-K 는 안 본다
    "EarningsPerShareDiluted": {"units": {"USD/shares": [sec_fact("2024-09-29", "2025-09-27", 7.5, 2025, "FY", "10-K", "2025-10-31")]}},
    # 현금흐름: 10-Q 는 누적 — Q1 3개월 · 6개월 · 9개월 · 연간 → 분기 값은 차이
    "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [
        sec_fact("2024-09-29", "2024-12-28", 30.0, 2025, "Q1", "10-Q", "2025-01-31"),
        sec_fact("2024-09-29", "2025-03-29", 55.0, 2025, "Q2", "10-Q", "2025-05-02"),
        sec_fact("2024-09-29", "2025-06-28", 80.0, 2025, "Q3", "10-Q", "2025-08-01"),
        sec_fact("2024-09-29", "2025-09-27", 110.0, 2025, "FY", "10-K", "2025-10-31"),
    ]}},
    "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [
        sec_fact("2024-09-29", "2025-06-28", 6.0, 2025, "Q3", "10-Q", "2025-08-01"),
        sec_fact("2024-09-29", "2025-09-27", 10.0, 2025, "FY", "10-K", "2025-10-31"),
    ]}},
    # 잔액: 연간은 10-K 의 회계연도 말만
    "Assets": {"units": {"USD": [
        sec_fact(None, "2025-09-27", 360.0, 2025, "FY", "10-K", "2025-10-31"),
        sec_fact(None, "2024-09-28", 365.0, 2025, "FY", "10-K", "2025-10-31"),
        sec_fact(None, "2025-06-28", 330.0, 2025, "Q3", "10-Q", "2025-08-01"),
    ]}},
}}}


@pytest.fixture
def sec_http(monkeypatch):
    from MarketPulsePlatform.providers.models.sec.utils import helpers

    monkeypatch.setattr(helpers, "_tickers", {"at": 0.0, "map": {}})
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    return lambda facts=SEC_FACTS: fake_http(monkeypatch, lambda url, kw: SEC_TICKERS if url.endswith("company_tickers.json") else facts)


def test_sec_income_annual_picks_first_tag_with_value(sec_http):
    from MarketPulsePlatform.providers.models.sec import sec_provider

    calls = sec_http()
    rows = execute(sec_provider, "IncomeStatement", {"symbol": "aapl"}).to_records()
    assert calls[1][0] == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    assert "@" in calls[1][1]["headers"]["User-Agent"]                                     # SEC 는 '이름 + 메일' User-Agent 필수
    assert [(r["line_item"], str(r["period_ending"]), r["value"], r["concept"]) for r in rows] == [
        ("Revenue", "2025-09-27", 400.0, "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("Revenue", "2024-09-28", 391.0, "Revenues"),                                              # 정정된 값 (늦게 낸 것)
        ("Net Income", "2025-09-27", 100.0, "NetIncomeLoss"),                                      # 8-K 값은 무시
        ("EPS (Diluted)", "2025-09-27", 7.5, "EarningsPerShareDiluted"),
    ]
    assert rows[1]["fiscal_year"] == "2024" and rows[1]["fiscal_period"] == "FY" and rows[2]["unit"] == "USD"
    assert rows[3]["unit"] == "USD/shares"


def test_sec_cash_flow_quarters_from_year_to_date(sec_http):
    from MarketPulsePlatform.providers.models.sec import sec_provider

    sec_http()
    rows = execute(sec_provider, "CashFlow", {"symbol": "AAPL", "period": "quarter", "limit": 4}).to_records()
    ocf = [(str(r["period_ending"]), r["value"], r["fiscal_period"]) for r in rows if r["line_item"] == "Operating Cash Flow"]
    assert ocf == [("2025-09-27", 30.0, "Q4"), ("2025-06-28", 25.0, "Q3"), ("2025-03-29", 25.0, "Q2"), ("2024-12-28", 30.0, "Q1")]
    fcf = [(str(r["period_ending"]), r["value"]) for r in rows if r["line_item"] == "Free Cash Flow"]
    assert fcf == [("2025-09-27", 26.0)] and rows[-1]["concept"] == "derived"           # 설비투자가 있는 기간만 · 맨 끝


def test_sec_balance_annual_and_financials(sec_http):
    from MarketPulsePlatform.providers.models.sec import sec_provider

    sec_http()
    rows = execute(sec_provider, "BalanceSheet", {"symbol": "AAPL"}).to_records()
    assert [(str(r["period_ending"]), r["value"]) for r in rows] == [("2025-09-27", 360.0), ("2024-09-28", 365.0)]   # 10-Q 분기 말은 빠진다
    rows = execute(sec_provider, "Financials", {"symbol": "AAPL", "limit": 1}).to_records()
    assert {r["statement"] for r in rows} == {"income", "balance", "cash_flow", "ratios"}
    assert {str(r["period_ending"]) for r in rows} == {"2025-09-27"}
    assert all(r["unit"] == "%" for r in rows if r["statement"] == "ratios")


def test_sec_errors(sec_http, monkeypatch):
    import MarketPulsePlatform.core.common.http as http
    from MarketPulsePlatform.providers.models.sec import sec_provider

    calls = sec_http()
    execute(sec_provider, "IncomeStatement", {"symbol": "320193"})                       # 숫자는 CIK 로 본다 — 티커 표를 받지 않는다
    assert [c[0] for c in calls] == ["https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"]
    with pytest.raises(MpError) as exc:
        execute(sec_provider, "IncomeStatement", {"symbol": "NOPE"})
    assert exc.value.status_code == 404 and exc.value.code == "not_found"
    with pytest.raises(MpError) as exc:
        execute(sec_provider, "IncomeStatement", {"symbol": "AAPL", "period": "weekly"})
    assert exc.value.status_code == 422

    sec_http({"cik": 1, "facts": {"ifrs-full": {}}})
    with pytest.raises(MpError) as exc:
        execute(sec_provider, "BalanceSheet", {"symbol": "brk.b"})                       # BRK.B → BRK-B · 해외 회계 기준만
    assert exc.value.code == "empty_data"

    async def not_found(url, **kw):
        if url.endswith("company_tickers.json"):
            return SEC_TICKERS
        raise http.HttpStatusError("HTTP 404", upstream_status=404)

    monkeypatch.setattr(http, "amake_json_request", not_found)
    with pytest.raises(MpError) as exc:
        execute(sec_provider, "CashFlow", {"symbol": "AAPL"})
    assert exc.value.code == "empty_data"
