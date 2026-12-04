"""Polygon 공매도 잔고 — /stocks/v1/short-interest (FINRA 격주 결제일 기준).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_short_interest import EquityShortInterestData, EquityShortInterestQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import SHORT_INTEREST_URL, get_all, short_interest_rows


class PolygonEquityShortInterestQueryParams(EquityShortInterestQueryParams):
    """Polygon EquityShortInterest Query."""


class PolygonEquityShortInterestData(EquityShortInterestData):
    """Polygon EquityShortInterest Data."""


class PolygonEquityShortInterestFetcher(ApiFetcher[PolygonEquityShortInterestQueryParams, list[PolygonEquityShortInterestData]]):
    """Polygon EquityShortInterest Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonEquityShortInterestQueryParams:
        return PolygonEquityShortInterestQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonEquityShortInterestQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        params = {"ticker": symbol, "sort": "settlement_date.desc", "limit": min(query.limit, 1000)}
        return short_interest_rows(symbol, await get_all(SHORT_INTEREST_URL, params, require_key(credentials, "polygon"), query.limit))

    @staticmethod
    def transform_data(query: PolygonEquityShortInterestQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonEquityShortInterestData]:
        return [PolygonEquityShortInterestData.model_validate(d) for d in data]
