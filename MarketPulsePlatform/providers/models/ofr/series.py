"""OFR 금융 스트레스 지수 — 전체와 부문별 기여도 (일, 0 = 평소 수준). 표준 모델 Series 의 ofr 구현.

원문: https://www.financialresearch.gov/financial-stress-index/
  요청: GET data/fsi.csv (2000년부터 전체)
받아 오기: 고른 칸만 세로로 펴고 기간으로 거른다
"""
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import in_range, split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.ofr.utils.helpers import FILE_URL, SERIES, series_rows


class OfrSeriesQueryParams(SeriesQueryParams):
    """OFR Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — FSI · CREDIT · EQUITY · SAFE · FUNDING · VOLATILITY")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class OfrSeriesData(SeriesData):
    """OFR Series Data."""


class OfrSeriesFetcher(ApiFetcher[OfrSeriesQueryParams, list[OfrSeriesData]]):
    """OFR Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OfrSeriesQueryParams:
        return OfrSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OfrSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        rows = series_rows(await http.amake_text_request(FILE_URL, timeout=60), query.symbol.split(","))
        return [r for r in rows if in_range(r["date"], query.start_date, query.end_date)]

    @staticmethod
    def transform_data(query: OfrSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OfrSeriesData]:
        return [OfrSeriesData.model_validate(d) for d in data]
