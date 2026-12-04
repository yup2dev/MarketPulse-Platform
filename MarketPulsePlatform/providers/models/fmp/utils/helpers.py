"""FMP(Financial Modeling Prep) 도우미 — stable API URL · 응답 검사 · 응답 → 행.

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable (키는 쿼리 apikey)
  시세 /quote?symbol=  · 개요 /profile?symbol=  · 재무제표 /income-statement · /balance-sheet-statement · /cash-flow-statement
  (?symbol=&period=annual|quarter&limit=) · 추정 /analyst-estimates?symbol=&period=&limit= · 투자의견 /grades-historical?symbol=
  (/grades-consensus 는 현재 합의) · 등급 변경 /grades?symbol= · 부문 매출 /revenue-product-segmentation ·
  /revenue-geographic-segmentation?symbol=&period= · 검색 /search-symbol?query=&limit= · 등락 상위 /most-actives ·
  /biggest-gainers · /biggest-losers · 지수 구성 /sp500-constituent · /nasdaq-constituent · /dowjones-constituent ·
  미 국채 금리 /treasury-rates?from=&to=
  오류는 HTTP 401/403 또는 200 + {"Error Message": …}
"""
from typing import Any, Optional

from MarketPulsePlatform.core.common import UnauthorizedError, UpstreamError

BASE_URL = "https://financialmodelingprep.com/stable"
#: 재무제표 → 경로
STATEMENT_PATHS = {"income": "income-statement", "balance": "balance-sheet-statement", "cash_flow": "cash-flow-statement"}
#: 재무제표 행에서 계정이 아닌 칸 (세로형으로 펼 때 뺀다)
STATEMENT_META = {"date", "symbol", "reportedCurrency", "cik", "filingDate", "acceptedDate", "fiscalYear", "period", "link", "finalLink"}
#: 지수 이름 → 구성 종목 경로
INDEX_PATHS = {"sp500": "sp500-constituent", "nasdaq": "nasdaq-constituent", "nasdaq100": "nasdaq-constituent",
               "dowjones": "dowjones-constituent", "dow30": "dowjones-constituent"}
#: 등락 상위 모델 → 경로
MOVER_PATHS = {"EquityActive": "most-actives", "EquityGainers": "biggest-gainers", "EquityLosers": "biggest-losers"}
#: 부문 종류 → 경로
SEGMENT_PATHS = {"product": "revenue-product-segmentation", "geographic": "revenue-geographic-segmentation"}
#: 국채 금리 칸 → (만기 이름, 만기 연수)
TREASURY_FIELDS = {"month1": ("1m", 1 / 12), "month2": ("2m", 2 / 12), "month3": ("3m", 0.25), "month6": ("6m", 0.5),
                   "year1": ("1y", 1), "year2": ("2y", 2), "year3": ("3y", 3), "year5": ("5y", 5), "year7": ("7y", 7),
                   "year10": ("10y", 10), "year20": ("20y", 20), "year30": ("30y", 30)}


def url(path: str) -> str:
    return f"{BASE_URL}/{path}"


def check(body: Any) -> list[dict[str, Any]]:
    """응답 → 행 목록. {"Error Message"} 는 예외 (키 문제면 401)."""
    if isinstance(body, dict):
        message = body.get("Error Message") or body.get("error")
        if message:
            if "apikey" in str(message).lower() or "api key" in str(message).lower():
                raise UnauthorizedError(f"FMP: {message}")
            raise UpstreamError(f"FMP: {message}", provider="fmp")
        return [body] if body else []
    return list(body or [])


def symbols(text: str) -> list[str]:
    return [s.strip().upper() for s in str(text or "").split(",") if s.strip()]


def number(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ── 시세 · 개요 ────────────────────────────────────────────
def quote_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"symbol": r.get("symbol"), "name": r.get("name"), "last_price": number(r.get("price")),
            "change_percent": number(r.get("changePercentage") if r.get("changePercentage") is not None else r.get("changesPercentage")),
            "volume": int(r["volume"]) if number(r.get("volume")) is not None else None,
            "change": number(r.get("change")), "open": number(r.get("open")), "previous_close": number(r.get("previousClose")),
            "day_high": number(r.get("dayHigh")), "day_low": number(r.get("dayLow")), "year_high": number(r.get("yearHigh")),
            "year_low": number(r.get("yearLow")), "market_cap": number(r.get("marketCap")), "exchange": r.get("exchange"),
            "price_avg_50": number(r.get("priceAvg50")), "price_avg_200": number(r.get("priceAvg200"))}


def profile_row(r: dict[str, Any]) -> dict[str, Any]:
    employees = r.get("fullTimeEmployees")
    return {"symbol": r.get("symbol"), "name": r.get("companyName"), "sector": r.get("sector"), "industry": r.get("industry"),
            "description": r.get("description"), "website": r.get("website"), "ceo": r.get("ceo"),
            "employees": int(employees) if str(employees or "").isdigit() else None, "country": r.get("country"),
            "exchange": r.get("exchange"), "currency": r.get("currency"), "market_cap": number(r.get("marketCap")),
            "beta": number(r.get("beta")), "cik": r.get("cik"), "isin": r.get("isin"), "ipo_date": r.get("ipoDate") or None,
            "image": r.get("image"), "address": r.get("address"), "city": r.get("city"), "state": r.get("state"),
            "phone": r.get("phone")}


# ── 재무제표 (세로형) ───────────────────────────────────────
def statement_rows(symbol: str, rows: list[dict[str, Any]], statement: Optional[str] = None) -> list[dict[str, Any]]:
    """기간 행 [{date, revenue, netIncome, …}] → [{symbol, period_ending, line_item, value}] (숫자 칸만 계정으로)."""
    out = []
    for r in rows:
        for key, value in r.items():
            if key in STATEMENT_META or number(value) is None:
                continue
            row = {"symbol": symbol, "period_ending": r.get("date"), "line_item": key, "value": number(value),
                   "fiscal_year": r.get("fiscalYear"), "fiscal_period": r.get("period"), "currency": r.get("reportedCurrency")}
            if statement:
                row["statement"] = statement
            out.append(row)
    return out


# ── 애널리스트 ─────────────────────────────────────────────
def estimate_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"symbol": r.get("symbol"), "period": r.get("date"), "eps_avg": number(r.get("epsAvg")),
            "eps_low": number(r.get("epsLow")), "eps_high": number(r.get("epsHigh")), "revenue_avg": number(r.get("revenueAvg")),
            "revenue_low": number(r.get("revenueLow")), "revenue_high": number(r.get("revenueHigh")),
            "num_analysts": r.get("numAnalystsEps"), "revenue_analysts": r.get("numAnalystsRevenue"),
            "ebitda_avg": number(r.get("ebitdaAvg")), "net_income_avg": number(r.get("netIncomeAvg"))}


def recommendation_row(r: dict[str, Any]) -> dict[str, Any]:
    pick = lambda short, long: r.get(short) if r.get(short) is not None else r.get(long)  # noqa: E731
    return {"symbol": r.get("symbol"), "date": r.get("date"),
            "strong_buy": pick("strongBuy", "analystRatingsStrongBuy"), "buy": pick("buy", "analystRatingsBuy"),
            "hold": pick("hold", "analystRatingsHold"), "sell": pick("sell", "analystRatingsSell"),
            "strong_sell": pick("strongSell", "analystRatingsStrongSell"), "consensus": r.get("consensus")}


def rating_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"symbol": r.get("symbol"), "date": r.get("date"), "firm": r.get("gradingCompany"), "action": r.get("action"),
            "from_grade": r.get("previousGrade") or None, "to_grade": r.get("newGrade") or None}


def segment_rows(symbol: str, segment_type: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """[{date, data: {부문: 매출}}] → 부문마다 한 행."""
    return [{"symbol": symbol, "period_ending": r.get("date"), "segment_type": segment_type, "segment": name, "revenue": number(v),
             "fiscal_year": r.get("fiscalYear"), "fiscal_period": r.get("period")}
            for r in rows if r.get("date") for name, v in (r.get("data") or {}).items()]


# ── 검색 · 등락 · 지수 · 국채 ──────────────────────────────────
def search_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"symbol": r.get("symbol"), "name": r.get("name"), "exchange": r.get("exchange"), "currency": r.get("currency"),
            "exchange_name": r.get("exchangeFullName")}


def mover_row(r: dict[str, Any]) -> dict[str, Any]:
    pct = r.get("changesPercentage") if r.get("changesPercentage") is not None else r.get("changePercentage")
    return {"symbol": r.get("symbol"), "name": r.get("name"), "price": number(r.get("price")), "change": number(r.get("change")),
            "change_percent": number(pct), "volume": number(r.get("volume")), "exchange": r.get("exchange")}


def index_row(r: dict[str, Any]) -> dict[str, Any]:
    return {"symbol": r.get("symbol"), "name": r.get("name"), "sector": r.get("sector"), "sub_sector": r.get("subSector"),
            "headquarter": r.get("headQuarter"), "date_first_added": r.get("dateFirstAdded") or None, "cik": r.get("cik")}


def treasury_curve_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """국채 금리 행들 중 가장 최근 날짜 하나 → 만기마다 한 행."""
    if not rows:
        return []
    latest = max(rows, key=lambda r: r.get("date") or "")
    return [{"date": latest["date"], "maturity": name, "maturity_years": round(years, 4), "rate": number(latest.get(field))}
            for field, (name, years) in TREASURY_FIELDS.items() if number(latest.get(field)) is not None]
