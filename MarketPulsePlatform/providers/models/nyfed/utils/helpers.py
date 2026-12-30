"""뉴욕 연준 도우미 — 계열 코드 · 요청 주소 · 응답 해석 (HTTP 없음).

공식 문서: https://markets.newyorkfed.org/static/docs/markets-api.html
"""
from collections import defaultdict
from datetime import date
from typing import Any

BASE_URL = "https://markets.newyorkfed.org/api"
#: 계열 코드 → (이름, 단위, 받는 곳, 응답 칸)
SERIES = {
    "SOFR": ("SOFR", "%", "sofr", "percentRate"),
    "SOFR99": ("SOFR 상위 1%", "%", "sofr", "percentPercentile99"),
    "EFFR": ("연방기금 실효금리", "%", "effr", "percentRate"),
    "TARGET_UPPER": ("목표 상단", "%", "effr", "targetRateTo"),
    "TARGET_LOWER": ("목표 하단", "%", "effr", "targetRateFrom"),
    "SOMA": ("연준 보유 채권", "USD", "soma", "total"),
    "RRP": ("역레포", "USD", "rrp", "totalAmtAccepted"),
}
PATHS = {"sofr": "/rates/secured/sofr/search.json", "effr": "/rates/unsecured/effr/search.json",
         "soma": "/soma/summary.json", "rrp": "/rp/reverserepo/propositions/search.json"}


def request(kind: str, start: date, end: date) -> tuple[str, dict[str, str]]:
    """받는 곳 → (주소, 파라미터). 보유 채권은 늘 전체를 준다."""
    return BASE_URL + PATHS[kind], {} if kind == "soma" else {"startDate": start.isoformat(), "endDate": end.isoformat()}


def daily_values(kind: str, field: str, response: dict[str, Any]) -> dict[str, float]:
    """응답 → {날짜: 값}. 역레포는 하루에 여러 번이면 더한다."""
    if kind == "soma":
        return {r["asOfDate"]: float(r[field]) for r in response["soma"]["summary"] if r.get(field)}
    if kind == "rrp":
        out: dict[str, float] = defaultdict(float)
        for r in response["repo"]["operations"]:
            out[r["operationDate"]] += r[field]
        return dict(out)
    return {r["effectiveDate"]: r[field] for r in response["refRates"] if r.get(field) is not None}
