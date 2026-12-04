"""Polygon 기간별 EPS — /vX/reference/financials 의 손익계산서 (기본 · 희석 EPS · 매출 · 이익).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.historical_eps import HistoricalEpsData, HistoricalEpsQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import FINANCIALS_URL, eps_rows, get_all


class PolygonHistoricalEpsQueryParams(HistoricalEpsQueryParams):
    """Polygon HistoricalEps Query."""


class PolygonHistoricalEpsData(HistoricalEpsData):
    """Polygon HistoricalEps Data."""

    eps_diluted: Optional[float] = Field(default=None, description="희석 EPS")
    revenue: Optional[float] = Field(default=None, description="매출")
    net_income: Optional[float] = Field(default=None, description="순이익")
    operating_income: Optional[float] = Field(default=None, description="영업이익")
    gross_profit: Optional[float] = Field(default=None, description="매출총이익")
    filing_date: Optional[date_type] = Field(default=None, description="제출일")


class PolygonHistoricalEpsFetcher(ApiFetcher[PolygonHistoricalEpsQueryParams, list[PolygonHistoricalEpsData]]):
    """Polygon HistoricalEps Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonHistoricalEpsQueryParams:
        return PolygonHistoricalEpsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonHistoricalEpsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        params = {"ticker": symbol, "timeframe": "quarterly" if query.period == "quarter" else "annual",
                  "order": "desc", "sort": "period_of_report_date", "limit": min(query.limit, 100)}
        return eps_rows(symbol, await get_all(FINANCIALS_URL, params, require_key(credentials, "polygon"), query.limit))

    @staticmethod
    def transform_data(query: PolygonHistoricalEpsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonHistoricalEpsData]:
        return [PolygonHistoricalEpsData.model_validate(d) for d in data]
