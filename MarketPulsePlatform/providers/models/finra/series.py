"""FINRA 마진 통계 — 증권사 고객의 마진부채와 예탁 현금 (월말 잔액). 표준 모델 Series 의 finra 구현.

원문: https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics
  요청: GET margin-statistics.xlsx (1997년부터 전체, 백만 달러)
  응답: 첫 줄이 머리글, 최근 달부터
받아 오기: 고른 칸을 달러로 바꿔 오래된 달부터 잇고 기간으로 거른다
"""
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import in_range, split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.finra.utils.helpers import FILE_URL, SERIES, series_rows, sheet_rows


class FinraSeriesQueryParams(SeriesQueryParams):
    """FINRA Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — MARGIN_DEBT · CASH_CREDIT · MARGIN_CREDIT")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class FinraSeriesData(SeriesData):
    """FINRA Series Data."""


class FinraSeriesFetcher(ApiFetcher[FinraSeriesQueryParams, list[FinraSeriesData]]):
    """FINRA Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FinraSeriesQueryParams:
        return FinraSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FinraSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        rows = series_rows(sheet_rows(await http.amake_bytes_request(FILE_URL)), query.symbol.split(","))
        return [r for r in rows if in_range(r["date"], query.start_date, query.end_date)]

    @staticmethod
    def transform_data(query: FinraSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FinraSeriesData]:
        return [FinraSeriesData.model_validate(d) for d in data]
