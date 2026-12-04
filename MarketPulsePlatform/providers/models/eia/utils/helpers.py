"""EIA(미 에너지정보청) 도우미 — URL · 분류표 · 기간 → 날짜 · 응답 → 행 (HTTP 없음).

공식 문서: https://www.eia.gov/opendata/documentation.php (API v2)
  계열 ID 로 받기(v1 호환): GET https://api.eia.gov/v2/seriesid/{계열 ID}?api_key=&start=&end=
      → {"response": {"data": [{"period": "2026-11-21" | "2026-11" | "2026-Q3" | "2026", "value", "series-description", "units"}]}}
  오류: {"error": "…", "code": 400} (4xx 로 오기도 한다)
  계열 ID 예: PET.WCESTUS1.W (주간 원유 재고) · STEO.BREPUUS.M (단기 전망 브렌트 가격)
"""
from typing import Any, Optional

from MarketPulsePlatform.core.common import UpstreamError

SERIES_URL = "https://api.eia.gov/v2/seriesid/{series_id}"

#: 주간 석유 현황(Weekly Petroleum Status Report) — 분류 → 계열 ID
PETROLEUM = {
    "crude_stocks": "PET.WCESTUS1.W",          # 원유 상업 재고 (SPR 제외, 천 배럴)
    "crude_stocks_spr": "PET.WCSSTUS1.W",      # 전략비축유 재고
    "gasoline_stocks": "PET.WGTSTUS1.W",       # 휘발유 재고
    "distillate_stocks": "PET.WDISTUS1.W",     # 증류유 재고
    "crude_production": "PET.WCRFPUS2.W",      # 원유 생산 (천 배럴/일)
    "crude_imports": "PET.WCRIMUS2.W",         # 원유 수입
    "refinery_utilization": "PET.WPULEUS3.W",  # 정제 가동률 (%)
    "gasoline_demand": "PET.WGFUPUS2.W",       # 휘발유 공급(수요 대용)
}
#: 단기 에너지 전망(STEO) — 분류 → 계열 ID (월간, 전망 구간 포함)
STEO = {
    "brent_price": "STEO.BREPUUS.M",               # 브렌트 현물 (달러/배럴)
    "wti_price": "STEO.WTIPUUS.M",                 # WTI 현물
    "henry_hub_price": "STEO.NGHHUUS.M",           # 천연가스 헨리허브 (달러/MMBtu)
    "us_crude_production": "STEO.COPRPUS.M",       # 미국 원유 생산 (백만 배럴/일)
    "world_liquids_production": "STEO.PAPR_WORLD.M",
    "world_liquids_consumption": "STEO.PATC_WORLD.M",
    "us_gasoline_retail_price": "STEO.MGRARUS.M",  # 미국 휘발유 소매 (달러/갤런)
}


def categories(value: Any, table: dict[str, str]) -> list[str]:
    """'crude_stocks,gasoline_stocks' · 'all' → 분류 목록. 모르는 분류는 ValueError."""
    raw = [c.strip().lower() for c in str(value or "all").split(",") if c.strip()]
    if raw in ([], ["all"]):
        return list(table)
    unknown = [c for c in raw if c not in table]
    if unknown:
        raise ValueError(f"Invalid category: {', '.join(unknown)}. Available: {', '.join(table)}")
    return raw


def period_date(period: Any) -> Optional[str]:
    """'2026-11-21' · '2026-11' · '2026-Q3' · '2026' → 기간 첫날 'YYYY-MM-DD'."""
    p = str(period or "")
    if len(p) == 10:
        return p
    if len(p) == 7 and p[4] == "-" and p[5:].isdigit():
        return f"{p}-01"
    if len(p) == 7 and p[5] == "Q":
        return f"{p[:4]}-{(int(p[6]) - 1) * 3 + 1:02d}-01"
    if len(p) == 4 and p.isdigit():
        return f"{p}-01-01"
    return None


def check(body: Any) -> list[dict[str, Any]]:
    if not isinstance(body, dict):
        raise UpstreamError("EIA: 응답이 JSON 객체가 아닙니다", provider="eia")
    if body.get("error"):
        raise UpstreamError(f"EIA: {body['error']}", provider="eia")
    return list((body.get("response") or {}).get("data") or [])


def observation_rows(series_id: str, data: list[dict[str, Any]], start: Optional[str], end: Optional[str]) -> list[dict[str, Any]]:
    """응답 data → [{date, symbol, value, name, unit}] 날짜순, 기간(YYYY-MM-DD 글자)으로 거른다."""
    rows = []
    for d in data:
        day = period_date(d.get("period"))
        if not day or (start and day < start) or (end and day > end):
            continue
        value = d.get("value")
        try:
            value = None if value in (None, "") else float(value)
        except (TypeError, ValueError):
            value = None
        rows.append({"date": day, "symbol": series_id, "value": value,
                     "name": d.get("series-description") or d.get("seriesDescription") or d.get("name"),
                     "unit": d.get("units") or d.get("unit")})
    return sorted(rows, key=lambda r: r["date"])
