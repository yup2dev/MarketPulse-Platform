"""테마 시계열 (ThemeSeries) · 헤드라인 — 문장은 값에서만 나온다."""
import pytest

from MarketPulsePlatform.core.common.errors import EmptyDataError
from MarketPulsePlatform.core.common.headlines import headline, money_text, new_level
from MarketPulsePlatform.providers.models.fred.utils import themes as fred
from MarketPulsePlatform.providers.models.sec.utils import helpers as sec_helpers
from MarketPulsePlatform.providers.models.sec.utils import themes as sec
from tests.test_providers_us import execute, fake_http, sec_fact


def test_money_text_uses_jo_and_eok():
    assert [money_text(v) for v in (1.107e12, 1e12, 2.304e11, 40.17e12)] == ["1.1조 달러", "1조 달러", "2,304억 달러", "40.2조 달러"]


def test_headline_picks_the_strongest_true_claim():
    q = lambda *values, start=2020: [(f"{start + i}Q1", v) for i, v in enumerate(values)]
    say = lambda points: headline("매출", points, step=1e12)
    assert say(q(0.8e12, 0.9e12, 1.1e12)) == "매출, 처음으로 1조 달러 넘었다"
    assert say(q(1.1e12, 1.2e12)) == "매출, 1.2조 달러로 사상 최대"                      # 고비는 이미 넘었다
    assert say(q(9e11, 1e11, 1e11, 1e11, 1e11, 1e11, 5e11)) == "매출, 5,000억 달러로 2020년 이후 최대"
    assert say(q(4e11, 5e11, 4e11, 3e11, 2e11)) == "매출 2,000억 달러, 1년 새 50% 줄었다"
    assert say(q(2e12)) == "매출 2조 달러"                                                # 비교할 과거가 없으면 '처음' 이라 하지 않는다
    assert new_level(1.5e12, [1.2e12], 1e12) is None


def quarters(first, values):
    return {sec.quarter_after(first, i): v for i, v in enumerate(values)}


def test_calendar_quarter_uses_the_middle_of_the_period():
    f = lambda a, b: {"start": sec_helpers.to_date(a), "end": sec_helpers.to_date(b)}
    assert sec.calendar_quarter(f("2026-06-01", "2026-08-31")) == "2026Q3"      # 오라클
    assert sec.calendar_quarter(f("2026-07-27", "2026-10-25")) == "2026Q3"      # 엔비디아
    assert sec.calendar_quarter(f("2025-12-01", "2026-02-28")) == "2026Q1"


def test_common_quarters_stop_at_a_gap_and_wait_for_every_company():
    a = quarters("2025Q1", [1] * 8)
    b = {q: 1 for q in a if q not in ("2025Q2", "2026Q4")}
    assert sec.common_quarters([a, b]) == ["2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
    assert sec.common_quarters([a, {}]) == []


def capex(per_company):
    return {"Capital Expenditure": {s: quarters("2024Q1", per_company) for s in sec.HYPERSCALERS}}


def test_capex_outlook_marks_estimates_and_first_trillion():
    # 회사마다 분기 200억 → 460억 달러 (2026Q3 까지)
    out = sec.theme_table("hyperscaler_capex", capex([v * 1e9 for v in (20, 20, 20, 20, 20, 20, 22, 26, 30, 36, 46)]))
    total = lambda year, est: sum(r["value"] for r in out["rows"] if r["period"] == year and r.get("estimate", False) is est)
    assert [r["period"] for r in out["rows"] if r.get("estimate")] == ["2026", "2027"]
    assert total("2025", False) == pytest.approx(5 * 88e9) and total("2025", True) == 0
    assert total("2026", False) == pytest.approx(5 * 112e9) and total("2027", False) == 0
    growth = (46 / 22) ** 0.25 - 1
    q4 = 5 * 46e9 * (1 + growth / 2)
    assert total("2026", True) == pytest.approx(q4)
    assert total("2027", True) > 4 * q4                                            # 줄어들어도 계속 는다
    md = out["metadata"]
    assert md["headline"] == "하이퍼스케일러 5사 설비투자, 2027년 처음으로 1조 달러 넘을 전망"
    assert "9,200억 달러" in md["subline"] and "자체 추정" in md["subline"] and "증권사 전망 아님" in md["note"]
    assert md["refs"] == [{"y": 1e12, "label": "1조 달러"}]


def test_capex_outlook_without_a_new_level_makes_no_first_claim():
    md = sec.theme_table("hyperscaler_capex", capex([20e9] * 11))["metadata"]
    assert md["headline"] == "하이퍼스케일러 5사 설비투자, 2027년 4,000억 달러 전망" and md["refs"] == []


def test_look_back_counts_years_the_estimate_fell_short():
    assert sec.look_back(quarters("2023Q1", [10] * 8 + [30] * 7), "2026Q3") == (1, 1)
    assert sec.look_back(quarters("2023Q1", [10] * 8 + [5] * 7), "2026Q3") == (1, 0)


def test_cash_theme_flags_spending_more_than_earned():
    lines = {"Capital Expenditure": {s: quarters("2025Q1", [5e9, 6e9, 7e9, 8e9, 12e9]) for s in sec.HYPERSCALERS},
             "Operating Cash Flow": {s: quarters("2025Q1", [10e9] * 5) for s in sec.HYPERSCALERS}}
    out = sec.theme_table("hyperscaler_cash", lines)
    assert [r["value"] for r in out["rows"]] == pytest.approx([50, 60, 70, 80, 120])
    assert out["metadata"]["headline"] == "하이퍼스케일러 5사, 처음으로 번 현금보다 더 많이 투자했다"
    with pytest.raises(EmptyDataError):
        sec.theme_table("hyperscaler_cash", {**lines, "Operating Cash Flow": {s: {} for s in sec.HYPERSCALERS}})


def test_sec_theme_fetches_concepts_and_skips_missing_tags(monkeypatch):
    from MarketPulsePlatform.core.common.http import HttpStatusError
    from MarketPulsePlatform.providers.models.sec import sec_provider

    ends = [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]
    facts = [sec_fact(f"{y}-{a}", f"{y}-{b}", 30e9, y, f"Q{i + 1}", "10-Q", f"{y + 1}-01-15")
             for y in (2025, 2026) for i, (a, b) in enumerate(ends)]

    def reply(url, kw):
        if url.endswith("company_tickers.json"):
            return {str(i): {"cik_str": i + 1, "ticker": s, "title": s} for i, s in enumerate(sec.AI_CHIPS)}
        if "/Revenues.json" not in url:
            raise HttpStatusError("HTTP 404", upstream_status=404)
        return {"units": {"USD": facts}}

    monkeypatch.setattr(sec_helpers, "_tickers", {"at": 0.0, "map": {}})
    monkeypatch.setattr(sec, "SLOT_SECONDS", 0)
    monkeypatch.setattr(sec, "_concepts", {})
    calls = fake_http(monkeypatch, reply)
    res = execute(sec_provider, "ThemeSeries", {"theme": "ai_chip_revenue"})
    rows = res.to_records()
    assert len(rows) == 8 * 4 and rows[0]["name"] == "엔비디아" and rows[-1]["period"] == "2026Q4"
    assert res.extra["metadata"]["headline"] == "AI 반도체 4사 분기 매출 1,200억 달러, 1년 새 0% 늘었다"
    assert calls[1][0].startswith("https://data.sec.gov/api/xbrl/companyconcept/CIK0000000001/us-gaap/")
    assert sum(c[0].endswith("company_tickers.json") for c in calls) == 1
    n = len(calls)
    execute(sec_provider, "ThemeSeries", {"theme": "ai_chip_revenue"})
    assert len(calls) == n                                                       # 한 시간 안에는 다시 받지 않는다 (404 도)


def fred_days(start_year, count):
    return [f"{start_year + i // 4}-{i % 4 * 3 + 1:02d}-01" for i in range(count)]


def test_fred_themes():
    days = fred_days(2025, 7)
    table = lambda theme, *cols: fred.theme_table(theme, {i: dict(zip(days, c)) for i, c in zip(fred.THEMES[theme]["series"], cols)})
    out = table("interest_vs_defense", [900, 1000, 1200, 1250, 1260, 1280, 1330], [1100, 1100, 1150, 1160, 1180, 1190, 1230])
    assert out["metadata"]["headline"] == "미국 정부 이자 지출, 5분기 연속 국방비보다 많다"
    assert out["rows"][-1]["value"] == 1230e9 and out["rows"][-1]["period"] == "2026Q3"
    out = table("federal_debt", [36.2e6, 36.9e6, 37.6e6, 38.5e6, 39.0e6, 39.4e6, 40.1e6])
    assert out["metadata"]["headline"] == "미국 정부 부채, 처음으로 40조 달러 넘었다" and "2.5조 달러 늘어" in out["metadata"]["subline"]
    out = table("it_investment", [1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6], [30] * 7)
    assert out["metadata"]["headline"] == "미국 IT 투자의 GDP 비중, 5.3%로 사상 최대" and "닷컴" not in out["metadata"]["subline"]


def test_fred_record_claims_use_the_whole_history():
    """차트는 2000년부터지만 '사상 최대' 는 그 앞 기록까지 본다."""
    days = fred_days(1998, 40)
    values = {"A679RC1Q027SBEA": dict(zip(days, [6.0] + [2.0] * 38 + [3.0])), "GDP": dict.fromkeys(days, 100.0)}
    out = fred.theme_table("it_investment", values)
    assert out["rows"][0]["date"] == "2000-01-01"
    assert out["metadata"]["headline"] == "미국 IT 투자의 GDP 비중, 3.0%로 1998년 이후 최대"


# ── 직접 만든 테마 (theme=custom) ─────────────────────────────────────────
@pytest.fixture
def companies(monkeypatch):
    """{(종목, 계정): 분기 값들} 을 SEC 에서 받은 것처럼. 2024Q1 부터."""
    values: dict = {}

    async def fetch(pairs):
        return [quarters("2024Q1", values.get((s, line), [])) for _, line, s in pairs]

    monkeypatch.setattr(sec, "fetch_lines", fetch)
    monkeypatch.setattr(sec, "this_quarter", lambda: "2026Q1")
    return values


def custom(provider, **params):
    res = execute(provider, "ThemeSeries", {"theme": "custom", **params})
    return res.to_records(), res.extra["metadata"]


def test_custom_sec_theme_measures(companies, monkeypatch):
    from MarketPulsePlatform.providers.models.sec import sec_provider

    companies[("NVDA", "Revenue")] = [30e9] * 4 + [60e9] * 4 + [90e9]
    companies[("BRK-B", "Revenue")] = [10e9] * 8                                       # 한 분기 늦게 보고
    companies[("AMZN", "Capital Expenditure")] = [20e9] * 4 + [40e9] * 5
    run = lambda **p: custom(sec_provider, symbols="nvda, brk.b,NVDA", **p)

    rows, md = run()
    assert [(r["symbol"], r["name"]) for r in rows[:2]] == [("NVDA", "엔비디아"), ("BRK-B", "BRK-B")]
    assert rows[-1]["period"] == "2025Q4" == md["as_of"] and "아직 없음" not in md["note"]     # 막 끝난 분기를 먼저 낸 것뿐
    with monkeypatch.context() as later:
        later.setattr(sec, "this_quarter", lambda: "2026Q3")
        assert "· BRK-B 의 다음 분기 값이 아직 없음" in run()[1]["note"]
    assert [(r["period"], r["value"]) for r in run(measure="total", period="annual")[0]] == [("2024", 160e9), ("2025", 280e9)]
    yoy = run(measure="yoy")[0]
    assert [r["period"] for r in yoy] == ["2025Q1", "2025Q2", "2025Q3", "2025Q4"] and yoy[0]["value"] == pytest.approx(75) and yoy[0]["unit"] == "%"
    ratio, md = run(measure="ratio", base_symbols="AMZN", base_item="Capital Expenditure")
    assert [r["value"] for r in ratio] == pytest.approx([200] * 4 + [175] * 4) and md["note"].startswith("매출 ÷ 설비투자")


def test_custom_sec_theme_projection_and_balances(companies):
    from MarketPulsePlatform.providers.models.sec import sec_provider

    companies[("JPM", "Net Income")] = [10e9, 11e9, 12e9, 13e9, 14e9, 15e9]
    companies[("JPM", "Cash & Equivalents")] = [1e9, 2e9, 3e9, 4e9, 5e9]
    rows, md = custom(sec_provider, symbols="JPM", item="Net Income", measure="total", period="annual", projection="true")
    assert [r["period"] for r in rows if r.get("estimate")] == ["2025", "2026"] and "증권사 전망 아님" in md["note"]
    rows, _ = custom(sec_provider, symbols="JPM", item="Cash & Equivalents", period="annual")
    assert [(r["period"], r["value"]) for r in rows] == [("2024", 4e9)]                 # 잔액은 더하지 않고 4분기 말 값
    companies[("LOSS", "Net Income")] = [-1e9] * 6
    from MarketPulsePlatform.core.common import InvalidParamsError
    with pytest.raises(InvalidParamsError):
        custom(sec_provider, symbols="LOSS", item="Net Income", period="annual", projection="true")
    with pytest.raises(EmptyDataError, match="NONE.*순이익"):
        custom(sec_provider, symbols="JPM,NONE", item="Net Income")
    companies[("OLD", "Net Income")] = [1e9] * 4                                        # 2024Q4 에서 끊김 — 조용히 옛 차트를 그리지 않는다
    with pytest.raises(EmptyDataError, match="OLD.*2024Q4"):
        custom(sec_provider, symbols="JPM,OLD", item="Net Income")


@pytest.mark.parametrize("params", [
    {}, {"symbols": ",".join(f"S{i}" for i in range(11))}, {"symbols": "A", "item": "EPS"}, {"symbols": "A", "measure": "ratio"},
    {"symbols": "A", "projection": True}, {"symbols": "A", "projection": True, "period": "annual", "item": "Total Assets"},
])
def test_custom_sec_theme_rejects_bad_choices(params):
    from pydantic import ValidationError

    from MarketPulsePlatform.providers.models.sec.themes import SecThemeSeriesQueryParams
    with pytest.raises(ValidationError):
        SecThemeSeriesQueryParams(theme="custom", **params)


def test_sec_items_exist_and_balances_share_the_quarter_of_flows():
    lines = {(st, name) for st, rows in sec_helpers.STATEMENTS.items() for name, *_ in rows} | {(st, name) for st, name, *_ in sec_helpers.DERIVED}
    assert {(st, item) for item, (_, st) in sec.ITEMS.items()} <= lines
    assert sec.calendar_quarter({"start": None, "end": sec_helpers.to_date("2026-10-25")}) == "2026Q3"
    assert sec.calendar_quarter({"start": None, "end": sec_helpers.to_date("2026-12-31")}) == "2026Q4"


FRED_SERIES = {   # 계열 → (이름, 단위, 주기, 관측치)
    "MONTHLY": ("Card Debt", "Billions of Dollars", "M", {f"{y}-{m:02d}-01": 100.0 * (y - 2023) for y in (2024, 2025) for m in range(1, 13)} | {"2026-01-01": 999.0}),
    "GDP": ("GDP", "Millions of Dollars", "Q", {d: 1e6 for d in fred_days(2024, 8)}),
    "RATE": ("Rate", "Percent", "Q", {d: 5.0 for d in fred_days(2024, 8)}),
    "YEARLY": ("Income", "Dollars", "A", {"2024-01-01": 50.0, "2025-01-01": 60.0}),
}


@pytest.fixture
def fred_http(monkeypatch):
    from MarketPulsePlatform.providers.models.fred.utils import helpers

    def reply(url, kw):
        p = kw["params"]
        if url.endswith("/search"):
            return {"seriess": [{"id": "GDP", "title": "GDP", "units": "Billions of Dollars", "frequency": "Quarterly", "observation_end": "2026-07-01"}]}
        title, units, frequency, values = FRED_SERIES[p["series_id"]]
        if url.endswith("/observations"):
            return {"observations": [{"date": d, "value": str(v)} for d, v in values.items()]}
        return {"seriess": [{"id": p["series_id"], "title": title, "units": units, "frequency_short": frequency}]}

    monkeypatch.setattr(helpers, "SLOT_SECONDS", 0)
    return fake_http(monkeypatch, reply)


def fred_custom(**params):
    from MarketPulsePlatform.providers.models.fred import fred_provider
    res = execute(fred_provider, "ThemeSeries", {"theme": "custom", **params}, credentials={"fred_api_key": "k"})
    return res.to_records(), res.extra["metadata"]


def test_custom_fred_theme(fred_http):
    from MarketPulsePlatform.core.common import InvalidParamsError

    rows, md = fred_custom(symbols="monthly")
    assert len(rows) == 8 and rows[-1]["period"] == "2025Q4" and rows[-1]["value"] == 200e9    # 한 달뿐인 2026Q1 은 뺀다
    assert rows[0]["name"] == "Card Debt" and rows[0]["unit"] == "USD" and md["note"] == "분기 평균"
    rows, _ = fred_custom(symbols="MONTHLY,GDP", measure="ratio", period="annual")
    assert [(r["period"], r["value"]) for r in rows] == [("2024", pytest.approx(10)), ("2025", pytest.approx(20))]
    rows, _ = fred_custom(symbols="MONTHLY,RATE", measure="yoy")                               # 단위가 달라도 증감률은 견줄 수 있다
    assert {r["symbol"]: r["value"] for r in rows if r["period"] == "2025Q1"} == {"MONTHLY": pytest.approx(100), "RATE": pytest.approx(0)}
    with pytest.raises(InvalidParamsError, match="단위"):
        fred_custom(symbols="MONTHLY,RATE")
    with pytest.raises(InvalidParamsError, match="연간"):
        fred_custom(symbols="YEARLY")
    assert [r["value"] for r in fred_custom(symbols="YEARLY", period="annual")[0]] == [50, 60]


def test_fred_average_keeps_a_year_with_one_missing_month():
    months = {f"{y}-{m:02d}-01": float(y) for y in (2024, 2025) for m in range(1, 13)} | {"2026-01-01": 9.0}
    del months["2025-10-01"]                                                                   # 발표되지 않은 달
    assert fred.by_period(months, "M", "annual") == {"2024-01-01": 2024, "2025-01-01": 2025}
    assert list(fred.by_period(months, "M", "quarter"))[-1] == "2025-10-01"                    # 한 달뿐인 2026Q1 은 뺀다


def test_fred_series_search(fred_http):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    rows = execute(fred_provider, "FredSearch", {"query": "gdp"}, credentials={"fred_api_key": "k"}).to_records()
    assert rows[0]["symbol"] == "GDP" and rows[0]["name"] == "GDP" and rows[0]["last_date"] == "2026-07-01"
    assert fred_http[0][1]["params"]["search_text"] == "gdp"
