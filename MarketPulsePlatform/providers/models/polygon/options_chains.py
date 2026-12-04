"""Polygon 옵션 체인 — /v3/snapshot/options/{기초자산} (호가 · 그릭스 · 내재변동성 · 미결제약정).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.options_chains import OptionsChainsData, OptionsChainsQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import OPTIONS_URL, get_all, option_rows


class PolygonOptionsChainsQueryParams(OptionsChainsQueryParams):
    """Polygon OptionsChains Query."""


class PolygonOptionsChainsData(OptionsChainsData):
    """Polygon OptionsChains Data."""

    exercise_style: Optional[str] = Field(default=None, description="행사 방식 (american · european)")
    change_percent: Optional[float] = Field(default=None, description="당일 등락률 (%)")
    underlying_price: Optional[float] = Field(default=None, description="기초자산 가격")


class PolygonOptionsChainsFetcher(ApiFetcher[PolygonOptionsChainsQueryParams, list[PolygonOptionsChainsData]]):
    """Polygon OptionsChains Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonOptionsChainsQueryParams:
        return PolygonOptionsChainsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonOptionsChainsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        params: dict[str, Any] = {"limit": 250}
        if query.expiration:
            params["expiration_date"] = query.expiration.isoformat()
        url = OPTIONS_URL.format(symbol=symbol)
        return option_rows(symbol, await get_all(url, params, require_key(credentials, "polygon"), query.limit))

    @staticmethod
    def transform_data(query: PolygonOptionsChainsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonOptionsChainsData]:
        return [PolygonOptionsChainsData.model_validate(d) for d in data]
