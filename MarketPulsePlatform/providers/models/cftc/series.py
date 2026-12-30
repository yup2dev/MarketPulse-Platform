"""CFTC 선물 포지션 — 투기 세력의 순포지션과 미결제약정 (주, 화요일 기준 · 금요일 발표). 표준 모델 Series 의 cftc 구현.

공식 문서: https://publicreporting.cftc.gov
  요청: GET /resource/{데이터셋}.json?$select=…&$where=…&$order=…&$limit=50000 (금융 선물 · 원자재 보고서가 따로다)
  응답: [{day, code, oi, longs, shorts}, …] — 숫자도 글자로 온다
symbol = 계약 코드/net (순포지션) · 계약 코드/oi (미결제약정). 금융 선물은 레버리지 펀드, 원자재는 머니매니저
받아 오기: 보고서마다 한 번씩 받아 매수 − 매도를 계산한다. 데이터 없는 계열은 경고로
"""
import asyncio
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import add_warning
from MarketPulsePlatform.core.common.series import split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.cftc.utils.helpers import CONTRACTS, SERIES, report_request, series_rows

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 3


class CftcSeriesQueryParams(SeriesQueryParams):
    """CFTC Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — 088691/net 금 순포지션 · 043602/oi 미국채 10년 미결제약정")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class CftcSeriesData(SeriesData):
    """CFTC Series Data."""


class CftcSeriesFetcher(ApiFetcher[CftcSeriesQueryParams, list[CftcSeriesData]]):
    """CFTC Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> CftcSeriesQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=365 * DEFAULT_YEARS)
        return CftcSeriesQueryParams(**values)

    @staticmethod
    async def aextract_data(query: CftcSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbols, end = query.symbol.split(","), query.end_date or date.today()
        codes: dict[str, list[str]] = {}
        for code in dict.fromkeys(SERIES[s][0] for s in symbols):
            codes.setdefault(CONTRACTS[code][1], []).append(code)
        calls = [report_request(report, wanted, query.start_date, end) for report, wanted in codes.items()]
        pages = await asyncio.gather(*(http.amake_json_request(url, params=params, timeout=90) for url, params in calls))
        rows = [r for page in pages for r in page]
        out: list[dict[str, Any]] = []
        for s in symbols:
            found = series_rows(rows, s)
            if not found:
                add_warning(f"{s}: 데이터 없음")
            out += found
        return out

    @staticmethod
    def transform_data(query: CftcSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[CftcSeriesData]:
        return [CftcSeriesData.model_validate(d) for d in data]
