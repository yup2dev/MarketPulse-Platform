"""Polygon 내부자 거래 — /v1/reference/insider-transactions (MarketPulse 가 쓰던 경로, 공개 문서로 확인 안 됨).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.insider_trading import InsiderTradingData, InsiderTradingQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import INSIDER_URL, get_all, insider_rows


class PolygonInsiderTradingQueryParams(InsiderTradingQueryParams):
    """Polygon InsiderTrading Query."""


class PolygonInsiderTradingData(InsiderTradingData):
    """Polygon InsiderTrading Data."""

    price: Optional[float] = Field(default=None, description="거래 단가")
    filing_date: Optional[date_type] = Field(default=None, description="제출일")
    acquisition_or_disposition: Optional[str] = Field(default=None, description="취득(A) · 처분(D)")
    shares_owned_after: Optional[float] = Field(default=None, description="거래 후 보유 주식 수")


class PolygonInsiderTradingFetcher(ApiFetcher[PolygonInsiderTradingQueryParams, list[PolygonInsiderTradingData]]):
    """Polygon InsiderTrading Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonInsiderTradingQueryParams:
        return PolygonInsiderTradingQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonInsiderTradingQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        params = {"ticker": symbol, "limit": min(query.limit, 1000)}
        return insider_rows(symbol, await get_all(INSIDER_URL, params, require_key(credentials, "polygon"), query.limit))

    @staticmethod
    def transform_data(query: PolygonInsiderTradingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonInsiderTradingData]:
        return [PolygonInsiderTradingData.model_validate(d) for d in data]
