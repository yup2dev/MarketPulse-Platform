"""Alpha Vantage 도우미 — URL · 응답 검사 · 시계열 응답 → 행 (HTTP 없음).

공식 문서: https://www.alphavantage.co/documentation/ (GET https://www.alphavantage.co/query?function=…&apikey=)
  GLOBAL_QUOTE (symbol)                → {"Global Quote": {"01. symbol", "02. open", …, "05. price", "06. volume",
                                           "07. latest trading day", "08. previous close", "09. change", "10. change percent": "1.2%"}}
  TIME_SERIES_DAILY · WEEKLY · MONTHLY → {"Time Series (Daily)" | "Weekly Time Series" | "Monthly Time Series":
                                           {날짜: {"1. open", "2. high", "3. low", "4. close", "5. volume"}}}
  FX_DAILY (from_symbol · to_symbol)   → {"Time Series FX (Daily)": {날짜: {"1. open", …, "4. close"}}}
  CURRENCY_EXCHANGE_RATE               → {"Realtime Currency Exchange Rate": {"5. Exchange Rate", "6. Last Refreshed", "8. Bid Price", "9. Ask Price"}}
  DIGITAL_CURRENCY_DAILY (symbol · market) → {"Time Series (Digital Currency Daily)": {날짜: {"1. open", …, "5. volume"}}}
  OVERVIEW (symbol)                    → {"Symbol", "Name", "Description", "Exchange", "Currency", "Country", "Sector", …}
  오류 · 한도는 200 으로 온다: {"Error Message"} · {"Note"} (분당 한도) · {"Information"} (일일 한도 · 유료 전용)
"""
from datetime import date
from typing import Any, Optional

from MarketPulsePlatform.core.common import NotFoundError, RateLimitError, UpstreamError

BASE_URL = "https://www.alphavantage.co/query"
#: 봉 간격 → (function, 응답 키)
SERIES = {"1d": ("TIME_SERIES_DAILY", "Time Series (Daily)"), "1wk": ("TIME_SERIES_WEEKLY", "Weekly Time Series"),
          "1mo": ("TIME_SERIES_MONTHLY", "Monthly Time Series")}
FX_KEY = "Time Series FX (Daily)"
CRYPTO_KEY = "Time Series (Digital Currency Daily)"
#: compact 는 최근 100개 — 시작일이 이보다 오래면 full
COMPACT_DAYS = 100


def check(body: Any) -> dict[str, Any]:
    """오류 · 한도 응답은 예외로."""
    if not isinstance(body, dict):
        raise UpstreamError("Alpha Vantage: 응답이 JSON 객체가 아닙니다", provider="alphavantage")
    if body.get("Error Message"):
        raise NotFoundError(f"Alpha Vantage: {body['Error Message']}")
    for key in ("Note", "Information"):
        if body.get(key):
            raise RateLimitError(f"Alpha Vantage: {body[key]}")
    return body


def num(v: Any) -> Optional[float]:
    """'1,234.5' · '1.2%' → 숫자, 'None' · '-' · 빈 값 → None."""
    if v in (None, "", "None", "-"):
        return None
    try:
        return float(str(v).replace(",", "").rstrip("%"))
    except ValueError:
        return None


def output_size(start: Optional[date]) -> str:
    return "full" if start and (date.today() - start).days > COMPACT_DAYS else "compact"


def ohlc_rows(series: dict[str, dict[str, Any]], start: Optional[date], end: Optional[date], volume: bool = True) -> list[dict[str, Any]]:
    """{날짜: {"1. open", …}} → 날짜순 OHLC(V) 행, 기간으로 거른다."""
    rows = []
    for day, v in (series or {}).items():
        if (start and day < start.isoformat()) or (end and day > end.isoformat()):
            continue
        row = {"date": day, "open": num(v.get("1. open")), "high": num(v.get("2. high")), "low": num(v.get("3. low")),
               "close": num(v.get("4. close"))}
        if volume:
            row["volume"] = num(v.get("5. volume"))
        rows.append(row)
    return sorted(rows, key=lambda r: r["date"])


def quote_row(symbol: str, body: dict[str, Any]) -> Optional[dict[str, Any]]:
    q = body.get("Global Quote") or {}
    if not q:
        return None
    volume = num(q.get("06. volume"))
    return {"symbol": q.get("01. symbol") or symbol, "last_price": num(q.get("05. price")),
            "change_percent": num(q.get("10. change percent")), "volume": int(volume) if volume is not None else None,
            "open": num(q.get("02. open")), "day_high": num(q.get("03. high")), "day_low": num(q.get("04. low")),
            "previous_close": num(q.get("08. previous close")), "change": num(q.get("09. change")),
            "latest_trading_day": q.get("07. latest trading day")}


#: OVERVIEW 칸 → EquityInfo 행 칸 (숫자)
OVERVIEW_NUMBERS = {
    "market_cap": "MarketCapitalization", "beta": "Beta", "pe_ratio": "PERatio", "peg_ratio": "PEGRatio", "book_value": "BookValue",
    "dividend_per_share": "DividendPerShare", "dividend_yield": "DividendYield", "eps": "EPS", "profit_margin": "ProfitMargin",
    "operating_margin": "OperatingMarginTTM", "return_on_equity": "ReturnOnEquityTTM", "return_on_assets": "ReturnOnAssetsTTM",
    "analyst_target_price": "AnalystTargetPrice", "year_high": "52WeekHigh", "year_low": "52WeekLow",
    "shares_outstanding": "SharesOutstanding",
}


def profile_row(body: dict[str, Any]) -> Optional[dict[str, Any]]:
    if not body.get("Symbol"):
        return None
    return {"symbol": body["Symbol"], "name": body.get("Name"), "sector": body.get("Sector"), "industry": body.get("Industry"),
            "description": body.get("Description"), "country": body.get("Country"), "exchange": body.get("Exchange"),
            "website": body.get("OfficialSite") or None, "currency": body.get("Currency"), "address": body.get("Address"),
            "cik": body.get("CIK"), "fiscal_year_end": body.get("FiscalYearEnd"),
            **{k: num(body.get(src)) for k, src in OVERVIEW_NUMBERS.items()}}


def fx_rate_row(base: str, quote: str, body: dict[str, Any]) -> Optional[dict[str, Any]]:
    r = body.get("Realtime Currency Exchange Rate") or {}
    rate = num(r.get("5. Exchange Rate"))
    if rate is None:
        return None
    return {"date": str(r.get("6. Last Refreshed") or "")[:10] or None, "base_currency": base, "counter_currency": quote,
            "rate": rate, "bid": num(r.get("8. Bid Price")), "ask": num(r.get("9. Ask Price"))}


def fx_rate_on(base: str, quote: str, series: dict[str, Any], on: date) -> Optional[dict[str, Any]]:
    """FX_DAILY 에서 on 이전 가장 최근 영업일의 종가."""
    rows = ohlc_rows(series, None, on, volume=False)
    if not rows:
        return None
    last = rows[-1]
    return {"date": last["date"], "base_currency": base, "counter_currency": quote, "rate": last["close"]}
