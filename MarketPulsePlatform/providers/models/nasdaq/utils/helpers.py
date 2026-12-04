"""Nasdaq.com 도우미 — 캘린더 API URL · 기간 · 값 정리 · 응답 → 행 (HTTP 없음).

공개 API (키 없음, 브라우저 User-Agent 가 없으면 막힌다):
  경제 지표  GET https://api.nasdaq.com/api/calendar/economicevents?date=YYYY-MM-DD
             → {"data": {"rows": [{"gmt": "08:30", "country", "eventName", "actual", "consensus", "previous"}]}}
  실적 발표  GET https://api.nasdaq.com/api/calendar/earnings?date=YYYY-MM-DD
             → {"data": {"rows": [{"symbol", "name", "marketCap": "$1,234", "fiscalQuarterEnding": "Sep/2025",
                                   "epsForecast": "$1.23" | "($0.12)", "noOfEsts", "lastYearRptDt": "11/02/2024",
                                   "lastYearEPS", "time": "time-pre-market" | "time-after-hours" | "time-not-supplied"}]}}
  값은 글자 — '&nbsp;' 같은 HTML 엔티티 · 빈 칸이 섞여 온다.
"""
import html
from datetime import date, datetime, timedelta
from typing import Any, Optional

ECONOMIC_URL = "https://api.nasdaq.com/api/calendar/economicevents"
EARNINGS_URL = "https://api.nasdaq.com/api/calendar/earnings"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json"}
#: 하루에 요청 한 번 — 너무 긴 기간은 막는다
MAX_DAYS = 31

#: 이벤트 이름 → 시장 영향 (소스에 중요도가 없어 이름으로 나눈다)
HIGH_KEYWORDS = ("fomc", "fed ", "federal funds", "interest rate", "rate decision", "nonfarm", "non-farm", "payroll",
                 "unemployment rate", "cpi", "consumer price", "core inflation", "pce", "gdp", "ism", "pmi", "retail sales")
MEDIUM_KEYWORDS = ("ppi", "producer price", "jobless", "claims", "confidence", "sentiment", "housing", "home sales",
                   "building permits", "durable goods", "industrial production", "trade balance", "crude oil", "inventories",
                   "employment", "wage", "export", "import")
#: time 칸 → 발표 시점
REPORTING_TIMES = {"time-pre-market": "bmo", "time-after-hours": "amc"}


def days(start: Optional[date], end: Optional[date]) -> list[date]:
    """start ~ end 의 날짜들 (비우면 오늘 하루). MAX_DAYS 를 넘으면 ValueError."""
    first = start or date.today()
    last = end or first
    if last < first:
        raise ValueError(f"end_date({last})가 start_date({first})보다 앞입니다")
    n = (last - first).days + 1
    if n > MAX_DAYS:
        raise ValueError(f"기간은 {MAX_DAYS}일까지입니다 ({n}일)")
    return [first + timedelta(days=i) for i in range(n)]


def clean(text: Any) -> Optional[str]:
    """HTML 엔티티 · 비분리 공백 정리, 빈 값은 None."""
    s = html.unescape(str(text or "")).replace("\xa0", " ").strip()
    return s or None


def money(text: Any) -> Optional[float]:
    """'$1,234.5' → 1234.5, '($0.12)' → -0.12, 빈 값 · 'N/A' → None."""
    s = (clean(text) or "").replace("$", "").replace(",", "")
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


def us_date(text: Any) -> Optional[date]:
    """'11/02/2024' → date, 아니면 None."""
    try:
        return datetime.strptime(clean(text) or "", "%m/%d/%Y").date()
    except ValueError:
        return None


def importance(event: str) -> str:
    name = event.lower()
    if any(k in name for k in HIGH_KEYWORDS):
        return "high"
    if any(k in name for k in MEDIUM_KEYWORDS):
        return "medium"
    return "low"


def response_rows(body: Any) -> list[dict[str, Any]]:
    """{"data": {"rows": [...]}} → 행 목록 (데이터 없는 날은 data 가 null)."""
    return list(((body or {}).get("data") or {}).get("rows") or [])


def economic_rows(day: date, rows: list[dict[str, Any]], country: Optional[str]) -> list[dict[str, Any]]:
    """경제 지표 응답 행 → 표준 칸. country 는 부분 일치 · 대소문자 무시로 거른다."""
    want = (country or "").strip().lower()
    out = []
    for r in rows:
        event = clean(r.get("eventName"))
        where = clean(r.get("country"))
        if not event or (want and want not in (where or "").lower()):
            continue
        out.append({"date": day, "time": clean(r.get("gmt")), "country": where, "event": event,
                    "actual": clean(r.get("actual")), "consensus": clean(r.get("consensus")),
                    "previous": clean(r.get("previous")), "importance": importance(event)})
    return out


def earnings_rows(day: date, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """실적 발표 응답 행 → 표준 칸 + nasdaq 전용 칸."""
    out = []
    for r in rows:
        symbol = clean(r.get("symbol"))
        if not symbol:
            continue
        ests = clean(r.get("noOfEsts"))
        out.append({
            "report_date": day, "symbol": symbol, "name": clean(r.get("name")), "eps_consensus": money(r.get("epsForecast")),
            "reporting_time": REPORTING_TIMES.get(clean(r.get("time")) or ""),
            "num_estimates": int(ests) if ests and ests.isdigit() else None, "market_cap": money(r.get("marketCap")),
            "fiscal_period_end": clean(r.get("fiscalQuarterEnding")),
            "last_year_report_date": us_date(r.get("lastYearRptDt")), "last_year_eps": money(r.get("lastYearEPS")),
        })
    return out
