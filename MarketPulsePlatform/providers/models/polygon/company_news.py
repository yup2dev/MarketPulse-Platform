"""Polygon 뉴스 — /v2/reference/news (종목을 비우면 전체 시장, next_url 로 limit 개까지).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.company_news import CompanyNewsData, CompanyNewsQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import NEWS_URL, get_all, news_rows


class PolygonCompanyNewsQueryParams(CompanyNewsQueryParams):
    """Polygon CompanyNews Query."""


class PolygonCompanyNewsData(CompanyNewsData):
    """Polygon CompanyNews Data."""

    author: Optional[str] = Field(default=None, description="기자")
    image_url: Optional[str] = Field(default=None, description="대표 이미지")
    keywords: Optional[str] = Field(default=None, description="키워드 (쉼표로)")
    sentiment: Optional[str] = Field(default=None, description="Polygon 감성 (종목:positive|negative|neutral, 쉼표로)")
    id: Optional[str] = Field(default=None, description="기사 ID")


class PolygonCompanyNewsFetcher(ApiFetcher[PolygonCompanyNewsQueryParams, list[PolygonCompanyNewsData]]):
    """Polygon CompanyNews Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonCompanyNewsQueryParams:
        return PolygonCompanyNewsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonCompanyNewsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"order": "desc", "sort": "published_utc", "limit": min(query.limit, 1000)}
        if query.symbol:
            params["ticker.any_of"] = ",".join(s.strip().upper() for s in query.symbol.split(",") if s.strip())
        if query.start_date:
            params["published_utc.gte"] = query.start_date.isoformat()
        if query.end_date:
            params["published_utc.lte"] = query.end_date.isoformat()
        return news_rows(await get_all(NEWS_URL, params, require_key(credentials, "polygon"), query.limit))

    @staticmethod
    def transform_data(query: PolygonCompanyNewsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonCompanyNewsData]:
        return [PolygonCompanyNewsData.model_validate(d) for d in data]
