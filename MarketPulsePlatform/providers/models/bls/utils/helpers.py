"""BLS(미 노동통계국) 도우미 — URL · 기간 나누기 · 기간 코드 → 날짜 · 응답 → 행 (HTTP 없음).

공식 문서: https://www.bls.gov/developers/api_signature_v2.htm · https://www.bls.gov/developers/api_faqs.htm
  POST https://api.bls.gov/publicAPI/v2/timeseries/data/  (키 없으면 v1)
       {"seriesid": [...], "startyear", "endyear", "registrationkey", "catalog": true}
       → {"status": "REQUEST_SUCCEEDED" | "REQUEST_NOT_PROCESSED", "message": [...],
          "Results": {"series": [{"seriesID", "catalog": {"series_title"}, "data": [{"year", "period": "M01", "value"}]}]}}
  GET  https://api.bls.gov/publicAPI/v2/surveys → {"Results": {"survey": [{"survey_abbreviation", "survey_name"}]}}
  한도: 요청 한 번에 계열 50개 · 20년 (키 없으면 25개 · 10년)
  기간 코드: M01~M12 월 · Q01~Q04 분기 · S01 · S02 반기 · A01 연 (M13 · Q05 · S03 은 연평균이라 뺀다)
"""
from datetime import date
from typing import Any, Optional

from MarketPulsePlatform.core.common import UpstreamError

V2_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
V1_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
SURVEYS_URL = "https://api.bls.gov/publicAPI/v2/surveys"
#: 키가 없을 때의 기본 기간
DEFAULT_YEARS = 10


def series_ids(text: str) -> list[str]:
    return [s.strip().upper() for s in str(text or "").split(",") if s.strip()]


def year_chunks(start: Optional[date], end: Optional[date], keyed: bool) -> list[tuple[int, int]]:
    """요청 한 번에 받을 수 있는 연도 구간들 (키 있으면 20년, 없으면 10년씩)."""
    last = (end or date.today()).year
    first = start.year if start else last - DEFAULT_YEARS + 1
    span = 20 if keyed else 10
    return [(y, min(y + span - 1, last)) for y in range(first, last + 1, span)]


def period_date(year: str, period: str) -> Optional[str]:
    """('2025', 'M03') → '2025-03-01'. 연평균 코드는 None."""
    try:
        y, kind, n = int(year), period[0], int(period[1:])
    except (TypeError, ValueError, IndexError):
        return None
    if kind == "M" and 1 <= n <= 12:
        return f"{y}-{n:02d}-01"
    if kind == "Q" and 1 <= n <= 4:
        return f"{y}-{(n - 1) * 3 + 1:02d}-01"
    if kind == "S" and n in (1, 2):
        return f"{y}-{1 if n == 1 else 7:02d}-01"
    if kind == "A" and n == 1:
        return f"{y}-01-01"
    return None


def check(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict) or body.get("status") != "REQUEST_SUCCEEDED":
        message = "; ".join((body or {}).get("message") or []) if isinstance(body, dict) else "응답이 비었습니다"
        raise UpstreamError(f"BLS: {message or (body or {}).get('status')}", provider="bls")
    return body


def series_rows(body: dict[str, Any], start: Optional[date], end: Optional[date]) -> list[dict[str, Any]]:
    """응답 → Series 행 (date · symbol · value · name), 기간으로 거른다."""
    rows = []
    for s in (body.get("Results") or {}).get("series") or []:
        sid, name = s.get("seriesID"), ((s.get("catalog") or {}).get("series_title"))
        for d in s.get("data") or []:
            day = period_date(d.get("year"), d.get("period") or "")
            if not day or (start and day < start.isoformat()) or (end and day > end.isoformat()):
                continue
            try:
                value: Optional[float] = float(str(d.get("value")).replace(",", ""))
            except ValueError:
                value = None   # '-' 등 통계 부호
            rows.append({"date": day, "symbol": sid, "value": value, "name": name, "unit": None,
                         "period": d.get("period"), "preliminary": any("preliminary" in str(f.get("text", "")).lower()
                                                                       for f in d.get("footnotes") or [] if f)})
    return rows


def survey_rows(body: Any, query: Optional[str]) -> list[dict[str, Any]]:
    want = (query or "").strip().lower()
    out = []
    for s in ((body or {}).get("Results") or {}).get("survey") or []:
        code, name = s.get("survey_abbreviation"), s.get("survey_name")
        if code and name and (not want or want in name.lower() or want == code.lower()):
            out.append({"symbol": code, "name": name})
    return out
