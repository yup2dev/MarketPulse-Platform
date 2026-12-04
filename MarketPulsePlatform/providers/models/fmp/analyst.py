"""FMP 애널리스트 — /grades-historical (투자의견 분포) · /grades (등급 변경).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.analyst_recommendations import AnalystRecommendationsData, AnalystRecommendationsQueryParams
from MarketPulsePlatform.core.standard_models.analyst_ratings import AnalystRatingsData, AnalystRatingsQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, rating_row, recommendation_row, url


class FmpAnalystRecommendationsQueryParams(AnalystRecommendationsQueryParams):
    """FMP AnalystRecommendations Query."""


class FmpAnalystRecommendationsData(AnalystRecommendationsData):
    """FMP AnalystRecommendations Data."""

    consensus: Optional[str] = Field(default=None, description="합의 의견")


class FmpAnalystRecommendationsFetcher(ApiFetcher[FmpAnalystRecommendationsQueryParams, list[FmpAnalystRecommendationsData]]):
    """FMP AnalystRecommendations Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpAnalystRecommendationsQueryParams:
        return FmpAnalystRecommendationsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpAnalystRecommendationsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url("grades-historical"), params={"symbol": query.symbol.upper(), "limit": query.limit, "apikey": key},
                                             timeout=30)
        return [recommendation_row(r) for r in check(body)][: query.limit]

    @staticmethod
    def transform_data(query: FmpAnalystRecommendationsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpAnalystRecommendationsData]:
        return [FmpAnalystRecommendationsData.model_validate(d) for d in data]


class FmpAnalystRatingsQueryParams(AnalystRatingsQueryParams):
    """FMP AnalystRatings Query."""


class FmpAnalystRatingsData(AnalystRatingsData):
    """FMP AnalystRatings Data."""


class FmpAnalystRatingsFetcher(ApiFetcher[FmpAnalystRatingsQueryParams, list[FmpAnalystRatingsData]]):
    """FMP AnalystRatings Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpAnalystRatingsQueryParams:
        return FmpAnalystRatingsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpAnalystRatingsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url("grades"), params={"symbol": query.symbol.upper(), "apikey": key}, timeout=30)
        return [rating_row(r) for r in check(body)][: query.limit]

    @staticmethod
    def transform_data(query: FmpAnalystRatingsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpAnalystRatingsData]:
        return [FmpAnalystRatingsData.model_validate(d) for d in data]
