"""Yahoo 모델 — exe 쪽 extract 를 가짜 yfinance 로 돌리고 서버 쪽 검증까지 (네트워크 · yfinance 없음)."""
import asyncio
import sys
import types
from datetime import date, datetime

import pytest

from MarketPulsePlatform.providers.models.yahoo import yahoo_provider


class Frame:
    """pandas DataFrame 흉내 — to_dict("records" | "index" | 기본 {열: {행: 값}})."""

    def __init__(self, rows: dict, index_name: str = "index"):
        self.rows = rows          # {행: {열: 값}}
        self.empty = not rows

    def to_dict(self, orient: str = "dict"):
        if orient == "records":
            return list(self.rows.values())
        if orient == "index":
            return self.rows
        cols: dict = {}
        for idx, row in self.rows.items():
            for col, value in row.items():
                cols.setdefault(col, {})[idx] = value
        return cols


class Series(dict):
    pass


TICKER = types.SimpleNamespace(
    info={"shortName": "Apple", "longName": "Apple Inc.", "regularMarketPrice": 190.5, "regularMarketChangePercent": 1.2,
          "regularMarketVolume": 1000, "currency": "USD", "marketCap": 3e12, "sector": "Technology", "industry": "Consumer Electronics",
          "longBusinessSummary": "phones", "fullTimeEmployees": 160000, "country": "United States", "exchange": "NMS",
          "trailingPE": 30.0, "priceToBook": 45.0, "dividendYield": 0.5, "beta": 1.2, "forwardPE": 28.0,
          "companyOfficers": [{"name": "Tim Cook", "title": "CEO & Director", "age": 63, "totalPay": 16e6},
                              {"name": "Luca", "title": "CFO", "yearBorn": 1964}]},
    dividends=Series({datetime(2025, 2, 10): 0.25, datetime(2025, 5, 12): 0.26, datetime(2024, 11, 8): 0.25}),
    splits=Series({datetime(2020, 8, 31): 4.0}),
    income_stmt=Frame({"Total Revenue": {datetime(2024, 9, 30): 391e9, datetime(2023, 9, 30): 383e9},
                       "Net Income": {datetime(2024, 9, 30): 94e9, datetime(2023, 9, 30): float("nan")}}),
    quarterly_income_stmt=Frame({"Total Revenue": {datetime(2025, 6, 30): 94e9}}),
    balance_sheet=Frame({"Total Assets": {datetime(2024, 9, 30): 365e9}}),
    quarterly_balance_sheet=Frame({}),
    cashflow=Frame({"Free Cash Flow": {datetime(2024, 9, 30): 108e9}}),
    quarterly_cashflow=Frame({}),
    institutional_holders=Frame({0: {"Date Reported": datetime(2025, 6, 30), "Holder": "Vanguard", "pctHeld": 0.09, "Shares": 1.4e9,
                                     "Value": 2.6e11, "pctChange": 0.01}}),
    mutualfund_holders=Frame({0: {"Date Reported": datetime(2025, 6, 30), "Holder": "VTSAX", "pctHeld": 0.03, "Shares": 4e8,
                                  "Value": 7e10}}),
    calendar={"Earnings Date": [date(2025, 10, 30)], "Earnings Average": 1.77, "Revenue Average": 1.02e11,
              "Ex-Dividend Date": date(2025, 8, 11), "Dividend Date": date(2025, 8, 14)},
    sec_filings=[{"date": date(2025, 8, 1), "type": "10-Q", "title": "Quarterly", "edgarUrl": "https://sec/1", "exhibits": {"EX-31": "u"}},
                 {"date": date(2025, 7, 31), "type": "8-K", "title": "Event", "edgarUrl": "https://sec/2"}],
    earnings_estimate=Frame({"0q": {"avg": 1.77, "low": 1.6, "high": 1.9, "numberOfAnalysts": 30, "yearAgoEps": 1.64, "growth": 0.08}}),
    revenue_estimate=Frame({"0q": {"avg": 1.02e11, "low": 9.9e10, "high": 1.05e11, "numberOfAnalysts": 28}}),
    insider_transactions=Frame({0: {"Shares": 1000, "Value": 190000, "URL": "", "Text": "Sale at price 190", "Insider": "COOK TIMOTHY",
                                    "Position": "CEO", "Transaction": "", "Start Date": datetime(2025, 4, 2), "Ownership": "D"}}),
    insider_purchases=Frame({0: {"Insider Purchases Last 6m": "Purchases", "Shares": 5000, "Trans": 3},
                             1: {"Insider Purchases Last 6m": "Sales", "Shares": 90000, "Trans": 12}}),
    insider_roster_holders=Frame({0: {"Name": "COOK TIMOTHY", "Position": "CEO", "URL": "", "Most Recent Transaction": "Sale",
                                      "Latest Transaction Date": datetime(2025, 4, 2), "Shares Owned Directly": 3.2e6}}),
)


@pytest.fixture
def fake_yf(monkeypatch):
    seen = []

    def ticker(symbol):
        seen.append(symbol)
        return TICKER

    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=ticker))
    return seen


def rows(model: str, params: dict) -> list[dict]:
    """exe 쪽 extract → (JSON 왕복) → 서버 쪽 transform_data."""
    import json

    fetcher = yahoo_provider.fetcher_dict[model]
    query = fetcher.make_query(params)
    raw = json.loads(json.dumps(asyncio.run(fetcher.run_extract(query, None))))   # exe → 서버는 JSON
    return [r.model_dump() for r in fetcher.transform_data(query, raw)]


def test_quote_profile_key_metrics_many_symbols(fake_yf):
    quotes = rows("EquityQuote", {"symbol": "aapl, msft"})
    assert fake_yf == ["AAPL", "MSFT"] and quotes[0]["last_price"] == 190.5 and quotes[0]["change_percent"] == 1.2
    profile = rows("EquityInfo", {"symbol": "AAPL"})[0]
    assert (profile["name"], profile["ceo"], profile["employees"]) == ("Apple Inc.", "Tim Cook", 160000)
    metrics = rows("KeyMetrics", {"symbol": "AAPL"})[0]
    assert metrics["pe_ratio"] == 30.0 and metrics["dividend_yield"] == 0.5 and metrics["forward_pe"] == 28.0


def test_dividends_and_splits(fake_yf):
    divs = rows("HistoricalDividends", {"symbol": "AAPL", "start_date": "2025-01-01"})
    assert [(str(r["date"]), r["amount"]) for r in divs] == [("2025-02-10", 0.25), ("2025-05-12", 0.26)]
    assert rows("HistoricalSplits", {"symbol": "AAPL"})[0]["ratio"] == 4.0


def test_statements_are_long_format(fake_yf):
    income = rows("IncomeStatement", {"symbol": "AAPL", "limit": 1})
    assert {(str(r["period_ending"]), r["line_item"], r["value"]) for r in income} == {
        ("2024-09-30", "Total Revenue", 391e9), ("2024-09-30", "Net Income", 94e9)}
    assert rows("IncomeStatement", {"symbol": "AAPL", "period": "quarter"})[0]["period_ending"] == date(2025, 6, 30)
    nan_row = [r for r in rows("IncomeStatement", {"symbol": "AAPL"}) if str(r["period_ending"]) == "2023-09-30" and r["line_item"] == "Net Income"]
    assert nan_row[0]["value"] is None
    statements = {r["statement"] for r in rows("Financials", {"symbol": "AAPL"})}
    assert statements == {"income", "balance", "cash_flow"}


def test_holders_calendar_filings_estimates_management(fake_yf):
    holders = rows("EquityHolders", {"symbol": "AAPL"})
    assert [(h["holder"], h["holder_type"]) for h in holders] == [("Vanguard", "institution"), ("VTSAX", "mutual_fund")]
    cal = rows("CompanyCalendar", {"symbol": "AAPL"})
    assert [(c["event"], str(c["date"])) for c in cal] == [("ex_dividend", "2025-08-11"), ("dividend_payment", "2025-08-14"),
                                                            ("earnings", "2025-10-30")]
    assert next(c for c in cal if c["event"] == "earnings")["eps_avg"] == 1.77
    filings = rows("CompanyFilings", {"symbol": "AAPL", "form_type": "10-q"})
    assert [(f["form_type"], f["url"]) for f in filings] == [("10-Q", "https://sec/1")] and filings[0]["exhibits"] == {"EX-31": "u"}
    est = rows("EquityEstimates", {"symbol": "AAPL"})[0]
    assert (est["period"], est["eps_avg"], est["revenue_avg"], est["num_analysts"]) == ("0q", 1.77, 1.02e11, 30)
    mgmt = rows("CompanyManagement", {"symbol": "AAPL"})
    assert [m["name"] for m in mgmt] == ["Tim Cook", "Luca"] and mgmt[1]["year_born"] == 1964


def test_insider_models(fake_yf):
    trade = rows("InsiderTrading", {"symbol": "AAPL"})[0]
    assert (trade["owner_name"], trade["transaction_type"], trade["shares"], str(trade["transaction_date"])) == (
        "COOK TIMOTHY", None, 1000.0, "2025-04-02")
    summary = rows("InsiderTradingSummary", {"symbol": "AAPL"})
    assert [(s["category"], s["transactions"]) for s in summary] == [("Purchases", 3), ("Sales", 12)]
    holder = rows("InsiderHolders", {"symbol": "AAPL"})[0]
    assert holder["shares_owned_directly"] == 3.2e6 and holder["url"] is None


def test_peers_calls_yahoo_recommendations(monkeypatch):
    import MarketPulsePlatform.core.common.http as http

    seen = {}

    def fake(url, **kw):
        seen["url"] = url
        return {"finance": {"result": [{"symbol": "AAPL", "recommendedSymbols": [{"symbol": "MSFT", "score": 0.3}, {"symbol": "GOOGL"}]}]}}

    monkeypatch.setattr(http, "make_json_request", fake)
    peers = rows("EquityPeers", {"symbol": "aapl"})
    assert seen["url"].endswith("/recommendationsbysymbol/AAPL") and [p["symbol"] for p in peers] == ["MSFT", "GOOGL"]
