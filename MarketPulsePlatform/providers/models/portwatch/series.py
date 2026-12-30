"""IMF PortWatch 해상 통로 통항 — 하루에 지나간 배의 수. 표준 모델 Series 의 portwatch 구현.

원문: https://portwatch.imf.org
  요청: GET …/Daily_Chokepoints_Data/FeatureServer/0/query?where=…&resultOffset=…&f=json (한 쪽 1,000행)
  응답: {features: [{attributes: {date, portname, n_total, n_tanker, …}}], exceededTransferLimit?}, 오류는 200 에 {error: {message}}
받아 오기: 쪽을 끝까지 넘기며 받아 통로 · 배 종류마다 세로로 편다. 위치 신호를 끈 배는 원문에서 빠진다
"""
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.portwatch.utils.helpers import QUERY_URL, SERIES, page_params, page_rows, series_rows

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 1


class PortwatchSeriesQueryParams(SeriesQueryParams):
    """PORTWATCH Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — HORMUZ · HORMUZ/tanker · SUEZ · MANDEB · CAPE · PANAMA · MALACCA")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class PortwatchSeriesData(SeriesData):
    """PORTWATCH Series Data."""


class PortwatchSeriesFetcher(ApiFetcher[PortwatchSeriesQueryParams, list[PortwatchSeriesData]]):
    """PORTWATCH Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PortwatchSeriesQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=365 * DEFAULT_YEARS)
        return PortwatchSeriesQueryParams(**values)

    @staticmethod
    async def aextract_data(query: PortwatchSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbols, rows, end = query.symbol.split(","), [], query.end_date or date.today()
        while True:
            response = await http.amake_json_request(QUERY_URL, params=page_params(symbols, query.start_date, end, len(rows)), timeout=60)
            page = page_rows(response)
            rows += page
            if not page or not response.get("exceededTransferLimit"):
                return series_rows(rows, symbols)

    @staticmethod
    def transform_data(query: PortwatchSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PortwatchSeriesData]:
        return [PortwatchSeriesData.model_validate(d) for d in data]
