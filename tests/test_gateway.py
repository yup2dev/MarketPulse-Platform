"""게이트웨이 — 화면이 늘 붙이는 파라미터를 받아 준다 (services/gateway)."""
from datetime import date

from MarketPulsePlatform.app.services.gateway import filter_dated_rows, normalize_params, period_start
from MarketPulsePlatform.providers.models.fred.series import FredSeriesFetcher
from MarketPulsePlatform.providers.models.marketpulse.server_monitor import MarketpulseServerSummaryFetcher


def test_period_tokens():
    today = date(2026, 12, 5)
    assert period_start("1y", today) == date(2025, 12, 5) and period_start("ytd", today) == date(2026, 1, 1)
    assert period_start("max", today) is None


def test_normalize_turns_period_into_dates_and_drops_unknown():
    params, (start, end), dropped = normalize_params(FredSeriesFetcher, {
        "symbol": "DGS10", "period": "1y", "ticker": "AAPL", "portfolioId": "", "provider": "fred", "rev": "1"})
    assert params["symbol"] == "DGS10" and "period" not in params and start and end == date.today().isoformat()
    assert dropped == ["rev", "ticker"]
    params, _, dropped = normalize_params(MarketpulseServerSummaryFetcher, {"symbol": "AAPL"})
    assert params == {} and dropped == ["symbol"]                       # 위젯이 늘 붙이는 symbol


def test_filter_dated_rows_newest_first():
    rows = [{"date": "2026-01-01"}, {"date": "2026-03-01"}, {"date": "2025-01-01"}]
    assert [r["date"] for r in filter_dated_rows(rows, "2026-01-01", None)] == ["2026-03-01", "2026-01-01"]
    assert filter_dated_rows([{"x": 1}], "2026-01-01", None) == [{"x": 1}]
    # 분봉 — 같은 날 안도 시각이 늦은 것이 위
    bars = [{"date": "2026-12-03T15:55:00-05:00"}, {"date": "2026-12-04T09:30:00-05:00"}, {"date": "2026-12-04T09:35:00-05:00"}]
    assert [r["date"][-14:-6] for r in filter_dated_rows(bars, "2026-12-03", "2026-12-04")] == ["09:35:00", "09:30:00", "15:55:00"]


def test_gateway_accepts_widget_params(client, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    from MarketPulsePlatform.app import deps
    deps.reset()
    r = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS2", "period": "5y", "ticker": "DGS2", "portfolioId": "x"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [x["date"] for x in body["results"]] == ["2026-11-03", "2026-11-02"]   # 최신이 위로
    assert body["extra"]["ignored_params"] == ["portfolioId", "ticker"]
