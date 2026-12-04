"""ECOS 도우미 — URL 조립 · 기간 문자열 · 응답 해석 (HTTP 없음).

공식 문서: https://ecos.bok.or.kr/api/#/DevGuide/DevSpeciflcation (StatisticSearch · 오류 코드)
"""
from datetime import date
from typing import Any, Optional
from urllib.parse import quote

from MarketPulsePlatform.core.common import UnauthorizedError, UpstreamError

BASE_URL = "https://ecos.bok.or.kr/api/StatisticSearch"

CYCLE_CHOICES = ["D", "M", "Q", "A"]

#: 응답 RESULT.CODE — INFO-200 은 오류가 아니라 '해당하는 데이터 없음'
NO_DATA = "INFO-200"
KEY_ERRORS = ("INFO-100",)   # 인증키가 유효하지 않음


def years_ago(today: date, years: int) -> date:
    """today 의 years 년 전 같은 날 (2월 29일은 28일로)."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def period_str(d: date, cycle: str) -> str:
    """날짜 → ECOS 기간 문자열. D:20240115 · M:202401 · Q:2024Q1 · A:2024."""
    c = (cycle or "D").upper()
    if c == "M":
        return d.strftime("%Y%m")
    if c == "Q":
        return f"{d.year}Q{(d.month - 1) // 3 + 1}"
    if c in ("A", "Y"):
        return str(d.year)
    return d.strftime("%Y%m%d")


def parse_period(s: Any) -> Optional[date]:
    """기간 문자열 → 기간 첫날. 20240115 · 2024-01-15 · 202401 · 2024Q1 · 2024S1 · 2024."""
    if s in (None, ""):
        return None
    if isinstance(s, date):
        return s
    t = str(s).strip().replace("-", "").replace("/", "").replace(".", "")
    try:
        if len(t) == 8 and t.isdigit():
            return date(int(t[:4]), int(t[4:6]), int(t[6:]))
        if len(t) == 6 and t.isdigit():
            return date(int(t[:4]), int(t[4:]), 1)
        if len(t) == 6 and t[4] in "Qq":
            return date(int(t[:4]), (int(t[5]) - 1) * 3 + 1, 1)
        if len(t) == 6 and t[4] in "Ss":
            return date(int(t[:4]), 1 if t[5] == "1" else 7, 1)
        if len(t) == 4 and t.isdigit():
            return date(int(t), 1, 1)
    except ValueError:
        return None
    return None


def to_float(v: Any) -> Optional[float]:
    """'1,234.5' → 1234.5. 빈 값 · 통계부호는 None."""
    if v in (None, "", "-", ".", "NaN"):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def parse_symbol(symbol: str) -> tuple[str, list[str]]:
    """'722Y001/0101000' → ('722Y001', ['0101000']). 통계표/항목1[/항목2/항목3]."""
    parts = [p.strip() for p in str(symbol).split("/")]
    if not 2 <= len(parts) <= 4 or not all(parts):
        raise ValueError(f"ECOS symbol 은 '통계표/항목1[/항목2/항목3]' 꼴입니다: {symbol!r}")
    return parts[0], parts[1:]


def split_symbols(v: Any) -> list[str]:
    """'A/1, B/2' → ['A/1', 'B/2'] (각각 parse_symbol 로 검사)."""
    symbols = [s.strip() for s in str(v or "").split(",") if s.strip()]
    if not symbols:
        raise ValueError("symbol 이 비었습니다")
    for s in symbols:
        parse_symbol(s)
    return symbols


def build_url(query: Any, symbol: str, api_key: str) -> str:
    """StatisticSearch URL — /{key}/json/kr/1/{limit}/{stat}/{cycle}/{start}/{end}/{item1}[/{item2}/{item3}]."""
    stat_code, item_codes = parse_symbol(symbol)
    start = period_str(query.start_date, query.cycle)
    end = period_str(query.end_date, query.cycle)
    parts = [api_key, "json", "kr", "1", str(query.limit), stat_code, query.cycle, start, end, *item_codes]
    return BASE_URL + "/" + "/".join(quote(str(p), safe="") for p in parts)


def item_name(row: dict[str, Any]) -> Optional[str]:
    """항목명 1~3 을 ' · ' 로 잇는다."""
    names = [str(row.get(f"ITEM_NAME{i}") or "").strip() for i in (1, 2, 3)]
    return " · ".join(n for n in names if n) or None


def response_rows(response: Any) -> list[dict[str, Any]]:
    """응답 → 행 목록. 데이터 없음은 빈 목록, 그 밖의 RESULT 는 예외."""
    result = response.get("RESULT") if isinstance(response, dict) else None
    if isinstance(result, dict) and result:
        code = str(result.get("CODE", ""))
        message = str(result.get("MESSAGE", "")).strip()
        if code == NO_DATA:
            return []
        if code in KEY_ERRORS:
            raise UnauthorizedError(f"ECOS {code}: {message}")
        raise UpstreamError(f"ECOS API 오류 {code}: {message}".strip(), provider="ecos")
    rows = (response or {}).get("StatisticSearch", {}).get("row")
    return rows if isinstance(rows, list) else []
