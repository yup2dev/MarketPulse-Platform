"""Yahoo 도우미 — yfinance 결과를 JSON 으로 보낼 수 있는 행으로 (exe 에서 돈다). HTTP 는 비슷한 종목(peers) 요청 하나뿐."""
import re
from datetime import date, datetime, timezone
from typing import Any, Optional

#: yfinance 열 → 표준 칸
COLUMNS = {"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"}


def with_change(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """날짜순으로 놓고 직전 유효 종가 대비 change · change_percent 를 붙인다."""
    rows = sorted(rows, key=lambda r: r["date"])
    previous: Optional[float] = None
    for row in rows:
        close = row.get("close")
        if close is not None and previous:
            row["change"] = round(close - previous, 6)
            row["change_percent"] = round((close - previous) / previous * 100, 4)
        if close is not None:
            previous = close
    return rows


#: 하루보다 짧은 봉 간격 — 봉 시각(분)까지 보낸다
INTRADAY = ("1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h")
#: Yahoo 가 받는 기간 꼴 (1d · 2d · 5d · 1mo · 6mo · 1y · 10y · ytd · max)
PERIOD = re.compile(r"^(\d+(d|wk|mo|y)|ytd|max)$")


def parse_period(value: Optional[str]) -> Optional[str]:
    """기간 문자열 검사 · 소문자로. 꼴이 다르면 ValueError (422)."""
    if value is None:
        return None
    v = str(value).strip().lower()
    if not PERIOD.match(v):
        raise ValueError("기간은 1d · 5d · 1mo · 6mo · 1y · ytd · max 꼴입니다")
    return v


def to_row(record: dict[str, Any], intraday: bool = False) -> dict[str, Any]:
    """yfinance 레코드 → 표준 칸 행. 분봉은 date 에 거래소 시각(ISO, 오프셋 포함)을, 그 밖은 날짜만."""
    stamp = record.get("Datetime", record.get("Date"))
    row: dict[str, Any] = {"date": stamp.isoformat() if intraday and isinstance(stamp, datetime) else to_day(stamp)}
    for source, name in COLUMNS.items():
        row[name] = to_plain(record.get(source))
    return row


def to_day(value: Any) -> str:
    """Timestamp · date · 문자열 → 'YYYY-MM-DD'."""
    if isinstance(value, datetime):   # pandas Timestamp 도 datetime 이다
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def to_plain(value: Any) -> Any:
    """numpy 숫자 → 파이썬 숫자, NaN → None."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


# ── yfinance 객체 → JSON 으로 보낼 수 있는 행 (exe 에서 돈다) ─────────────────
# yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
#   Ticker.info (dict) · fast_info · dividends / splits (Series 날짜 → 값) · income_stmt / balance_sheet / cashflow
#   (+ quarterly_…, DataFrame 행 = 계정 · 열 = 기간 끝) · calendar (dict) · sec_filings (list[dict]) · earnings_estimate /
#   revenue_estimate (DataFrame 행 = 기간 0q · +1q · 0y · +1y) · institutional_holders / mutualfund_holders ·
#   insider_transactions · insider_purchases · insider_roster_holders (DataFrame)
PEERS_URL = "https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/{symbol}"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
#: 재무제표 → (연간 속성, 분기 속성)
STATEMENTS = {"income": ("income_stmt", "quarterly_income_stmt"), "balance": ("balance_sheet", "quarterly_balance_sheet"),
              "cash_flow": ("cashflow", "quarterly_cashflow")}


def symbols(text: str) -> list[str]:
    """'aapl, msft' → ['AAPL', 'MSFT']."""
    return [s.strip().upper() for s in str(text or "").split(",") if s.strip()]


def optional_day(value: Any) -> Optional[str]:
    """날짜 · Timestamp · epoch 초 · 'YYYY-MM-DD…' → 'YYYY-MM-DD', 비었거나 못 읽으면 None."""
    value = to_plain(value)
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc).date().isoformat()
    text = to_day(value)
    return text if len(text) == 10 and text[4] == "-" else None


def number(value: Any) -> Optional[float]:
    value = to_plain(value)
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def integer(value: Any) -> Optional[int]:
    n = number(value)
    return None if n is None else int(n)


def in_range(day: str, start: Optional[date], end: Optional[date]) -> bool:
    return (start is None or day >= start.isoformat()) and (end is None or day <= end.isoformat())


def series_rows(series: Any, value_name: str, start: Optional[date] = None, end: Optional[date] = None) -> list[dict[str, Any]]:
    """Series(날짜 → 값) → [{date, value_name}] 날짜순, 기간으로 거른다."""
    rows = []
    for key, value in (series.items() if series is not None else []):
        day = optional_day(key)
        if day and in_range(day, start, end) and number(value) is not None:
            rows.append({"date": day, value_name: number(value)})
    return sorted(rows, key=lambda r: r["date"])


def records(frame: Any) -> list[dict[str, Any]]:
    """DataFrame → dict 목록 (없거나 비었으면 [])."""
    if frame is None or getattr(frame, "empty", False):
        return []
    return list(frame.to_dict("records"))


def statement_rows(symbol: str, frame: Any, limit: int, statement: Optional[str] = None) -> list[dict[str, Any]]:
    """재무제표 DataFrame(행 = 계정, 열 = 기간 끝) → 세로형 [{symbol, period_ending, line_item, value}] 최근 기간 limit 개."""
    if frame is None or getattr(frame, "empty", False):
        return []
    by_period = frame.to_dict()   # {기간 끝: {계정: 값}}
    periods = sorted(by_period, key=lambda p: to_day(p), reverse=True)[:limit]
    rows = []
    for period in periods:
        for item, value in by_period[period].items():
            row = {"symbol": symbol, "period_ending": to_day(period), "line_item": str(item), "value": number(value)}
            if statement:
                row["statement"] = statement
            rows.append(row)
    return rows


def quote_row(symbol: str, info: dict[str, Any]) -> dict[str, Any]:
    """Ticker.info → EquityQuote 행."""
    pick = lambda *keys: next((info.get(k) for k in keys if info.get(k) is not None), None)  # noqa: E731
    return {
        "symbol": symbol, "name": pick("shortName", "longName"),
        "last_price": number(pick("regularMarketPrice", "currentPrice")),
        "change_percent": number(info.get("regularMarketChangePercent")), "volume": integer(pick("regularMarketVolume", "volume")),
        "currency": info.get("currency"), "previous_close": number(pick("regularMarketPreviousClose", "previousClose")),
        "open": number(pick("regularMarketOpen", "open")), "day_high": number(pick("regularMarketDayHigh", "dayHigh")),
        "day_low": number(pick("regularMarketDayLow", "dayLow")), "market_cap": number(info.get("marketCap")),
        "year_high": number(info.get("fiftyTwoWeekHigh")), "year_low": number(info.get("fiftyTwoWeekLow")),
        "exchange": info.get("exchange"),
    }


def ceo_name(officers: Any) -> Optional[str]:
    for officer in officers or []:
        if "ceo" in str(officer.get("title") or "").lower() or "chief executive" in str(officer.get("title") or "").lower():
            return officer.get("name")
    return None


def profile_row(symbol: str, info: dict[str, Any]) -> dict[str, Any]:
    """Ticker.info → EquityInfo 행."""
    return {
        "symbol": symbol, "name": info.get("longName") or info.get("shortName"), "sector": info.get("sector"),
        "industry": info.get("industry"), "description": info.get("longBusinessSummary"), "website": info.get("website"),
        "ceo": ceo_name(info.get("companyOfficers")), "employees": integer(info.get("fullTimeEmployees")),
        "country": info.get("country"), "exchange": info.get("exchange"), "city": info.get("city"), "state": info.get("state"),
        "address": info.get("address1"), "phone": info.get("phone"), "currency": info.get("currency"),
        "market_cap": number(info.get("marketCap")),
    }


#: KeyMetrics 칸 → Ticker.info 키
KEY_METRICS = {
    "market_cap": "marketCap", "pe_ratio": "trailingPE", "price_to_book": "priceToBook", "dividend_yield": "dividendYield",
    "return_on_equity": "returnOnEquity", "debt_to_equity": "debtToEquity", "beta": "beta",
    "forward_pe": "forwardPE", "peg_ratio": "trailingPegRatio", "price_to_sales": "priceToSalesTrailing12Months",
    "enterprise_value": "enterpriseValue", "ev_to_ebitda": "enterpriseToEbitda", "ev_to_revenue": "enterpriseToRevenue",
    "profit_margin": "profitMargins", "operating_margin": "operatingMargins", "gross_margin": "grossMargins",
    "return_on_assets": "returnOnAssets", "current_ratio": "currentRatio", "quick_ratio": "quickRatio",
    "payout_ratio": "payoutRatio", "eps_ttm": "trailingEps", "eps_forward": "forwardEps", "book_value": "bookValue",
    "revenue_growth": "revenueGrowth", "earnings_growth": "earningsGrowth",
}


def key_metrics_row(symbol: str, info: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {"symbol": symbol, **{k: number(info.get(src)) for k, src in KEY_METRICS.items()}}
    if row["dividend_yield"] is not None and row["dividend_yield"] > 1:   # 버전에 따라 % 로 온다 (0.5 = 0.5%)
        row["dividend_yield"] = row["dividend_yield"] / 100
    return row


def management_rows(symbol: str, info: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"symbol": symbol, "name": o.get("name"), "title": o.get("title"), "age": integer(o.get("age")),
             "pay": number(o.get("totalPay")), "year_born": integer(o.get("yearBorn")),
             "exercised_value": number(o.get("exercisedValue"))}
            for o in info.get("companyOfficers") or [] if o.get("name")]


def holder_rows(symbol: str, frame: Any, holder_type: str) -> list[dict[str, Any]]:
    return [{"symbol": symbol, "holder": r.get("Holder"), "shares": number(r.get("Shares")), "value": number(r.get("Value")),
             "percent_held": number(r.get("pctHeld")), "date_reported": optional_day(r.get("Date Reported")),
             "percent_change": number(r.get("pctChange")), "holder_type": holder_type}
            for r in records(frame) if r.get("Holder")]


def calendar_rows(symbol: str, calendar: Any) -> list[dict[str, Any]]:
    """Ticker.calendar(dict) → 일정 행. 실적 발표일에는 EPS · 매출 추정을 붙인다."""
    cal = calendar or {}
    estimates = {"eps_avg": number(cal.get("Earnings Average")), "eps_low": number(cal.get("Earnings Low")),
                 "eps_high": number(cal.get("Earnings High")), "revenue_avg": number(cal.get("Revenue Average")),
                 "revenue_low": number(cal.get("Revenue Low")), "revenue_high": number(cal.get("Revenue High"))}
    rows = []
    earnings = cal.get("Earnings Date") or []
    for d in (earnings if isinstance(earnings, (list, tuple)) else [earnings]):
        if optional_day(d):
            rows.append({"symbol": symbol, "event": "earnings", "date": optional_day(d), **estimates})
    for key, event in (("Ex-Dividend Date", "ex_dividend"), ("Dividend Date", "dividend_payment")):
        if optional_day(cal.get(key)):
            rows.append({"symbol": symbol, "event": event, "date": optional_day(cal.get(key))})
    return sorted(rows, key=lambda r: r["date"])


def filing_rows(symbol: str, filings: Any, form_types: Optional[str], limit: int) -> list[dict[str, Any]]:
    wanted = {f.strip().upper() for f in (form_types or "").split(",") if f.strip()}
    rows = []
    for f in filings or []:
        form = str(f.get("type") or "").upper()
        day = optional_day(f.get("date") or f.get("epochDate"))
        if not form or not day or (wanted and form not in wanted):
            continue
        rows.append({"symbol": symbol, "filing_date": day, "form_type": form, "title": f.get("title"), "url": f.get("edgarUrl"),
                     "exhibits": {k: v for k, v in (f.get("exhibits") or {}).items()} or None})
    return sorted(rows, key=lambda r: r["filing_date"], reverse=True)[:limit]


def estimate_rows(symbol: str, earnings: Any, revenue: Any) -> list[dict[str, Any]]:
    """earnings_estimate · revenue_estimate (행 = 기간) → 기간마다 한 행."""
    eps = earnings.to_dict("index") if earnings is not None and not getattr(earnings, "empty", False) else {}
    rev = revenue.to_dict("index") if revenue is not None and not getattr(revenue, "empty", False) else {}
    rows = []
    for period in list(dict.fromkeys([*eps, *rev])):
        e, r = eps.get(period, {}), rev.get(period, {})
        rows.append({"symbol": symbol, "period": str(period),
                     "eps_avg": number(e.get("avg")), "eps_low": number(e.get("low")), "eps_high": number(e.get("high")),
                     "revenue_avg": number(r.get("avg")), "revenue_low": number(r.get("low")), "revenue_high": number(r.get("high")),
                     "num_analysts": integer(e.get("numberOfAnalysts")), "eps_year_ago": number(e.get("yearAgoEps")),
                     "eps_growth": number(e.get("growth")), "revenue_analysts": integer(r.get("numberOfAnalysts")),
                     "revenue_year_ago": number(r.get("yearAgoRevenue")), "revenue_growth": number(r.get("growth"))})
    return rows


def insider_rows(symbol: str, frame: Any, limit: int) -> list[dict[str, Any]]:
    return [{"symbol": symbol, "transaction_date": optional_day(r.get("Start Date")), "owner_name": r.get("Insider"),
             "owner_title": r.get("Position"), "transaction_type": r.get("Transaction") or None, "shares": number(r.get("Shares")),
             "value": number(r.get("Value")), "ownership": r.get("Ownership"), "text": r.get("Text") or None,
             "url": r.get("URL") or None}
            for r in records(frame)[:limit]]


def insider_summary_rows(symbol: str, frame: Any) -> list[dict[str, Any]]:
    rows = []
    for r in records(frame):
        label = next((v for k, v in r.items() if str(k).startswith("Insider Purchases")), None)
        if label:
            rows.append({"symbol": symbol, "category": str(label), "shares": number(r.get("Shares")),
                         "transactions": integer(r.get("Trans"))})
    return rows


def insider_holder_rows(symbol: str, frame: Any) -> list[dict[str, Any]]:
    return [{"symbol": symbol, "name": r.get("Name"), "position": r.get("Position"),
             "latest_transaction": r.get("Most Recent Transaction"),
             "latest_transaction_date": optional_day(r.get("Latest Transaction Date")),
             "shares_owned_directly": number(r.get("Shares Owned Directly")),
             "shares_owned_indirectly": number(r.get("Shares Owned Indirectly")), "url": r.get("URL") or None}
            for r in records(frame) if r.get("Name")]


def peer_rows(body: Any) -> list[dict[str, Any]]:
    """recommendationsbysymbol 응답 → [{symbol, score}]."""
    results = ((body or {}).get("finance") or {}).get("result") or []
    return [{"symbol": p.get("symbol"), "score": number(p.get("score"))}
            for res in results for p in res.get("recommendedSymbols") or [] if p.get("symbol")]
