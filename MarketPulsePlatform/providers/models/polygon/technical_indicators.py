"""Polygon 기술 지표 — /v1/indicators/{sma|ema|rsi|macd}/{종목} (Polygon 이 계산한 값).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.technical_indicators import TechnicalIndicatorsData, TechnicalIndicatorsQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import INDICATOR_URL, indicator_rows


class PolygonTechnicalIndicatorsQueryParams(TechnicalIndicatorsQueryParams):
    """Polygon TechnicalIndicators Query."""


class PolygonTechnicalIndicatorsData(TechnicalIndicatorsData):
    """Polygon TechnicalIndicators Data."""

    signal: Optional[float] = Field(default=None, description="MACD 시그널")
    histogram: Optional[float] = Field(default=None, description="MACD 히스토그램")


class PolygonTechnicalIndicatorsFetcher(ApiFetcher[PolygonTechnicalIndicatorsQueryParams, list[PolygonTechnicalIndicatorsData]]):
    """Polygon TechnicalIndicators Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonTechnicalIndicatorsQueryParams:
        return PolygonTechnicalIndicatorsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonTechnicalIndicatorsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        params: dict[str, Any] = {"timespan": query.timespan, "series_type": query.series_type, "order": "desc",
                                  "limit": query.limit, "apiKey": require_key(credentials, "polygon")}
        if query.indicator != "macd":
            params["window"] = query.window
        if query.start_date:
            params["timestamp.gte"] = query.start_date.isoformat()
        if query.end_date:
            params["timestamp.lte"] = query.end_date.isoformat()
        body = await http.amake_json_request(INDICATOR_URL.format(indicator=query.indicator, symbol=symbol), params=params, timeout=30)
        return indicator_rows(symbol, query.indicator, body)

    @staticmethod
    def transform_data(query: PolygonTechnicalIndicatorsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonTechnicalIndicatorsData]:
        return [PolygonTechnicalIndicatorsData.model_validate(d) for d in data]
