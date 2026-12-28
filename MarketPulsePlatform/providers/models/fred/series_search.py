"""FRED 계열 검색 — 이름으로 계열 ID 를 찾는다 (많이 쓰는 순). 표준 모델 SeriesSearch 의 fred 구현.

공식 문서: https://fred.stlouisfed.org/docs/api/fred/series_search.html
  요청: GET https://api.stlouisfed.org/fred/series/search?search_text=…&order_by=popularity
  응답: {"seriess": [{id, title, units, frequency, observation_end, popularity, …}]}
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.series_search import SeriesSearchData, SeriesSearchQueryParams
from MarketPulsePlatform.providers.models.fred.utils.helpers import SEARCH_URL, fred_json


class FredSeriesSearchQueryParams(SeriesSearchQueryParams):
    """FRED Series Search Query."""

    query: str = Field(min_length=2, description="검색어 (영어 — 예: credit card, unemployment)")
    limit: int = Field(default=20, ge=1, le=100, description="최대 결과 수")


class FredSeriesSearchData(SeriesSearchData):
    """FRED Series Search Data — symbol = 계열 ID."""

    __alias_dict__ = {"symbol": "id", "name": "title", "unit": "units", "last_date": "observation_end"}

    unit: Optional[str] = Field(default=None, description="단위")
    frequency: Optional[str] = Field(default=None, description="주기")
    last_date: Optional[str] = Field(default=None, description="마지막 관측 기간의 첫날")


class FredSeriesSearchFetcher(ApiFetcher[FredSeriesSearchQueryParams, list[FredSeriesSearchData]]):
    """FRED Series Search Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredSeriesSearchQueryParams:
        return FredSeriesSearchQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredSeriesSearchQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        body = await fred_json(SEARCH_URL, require_key(credentials, "fred"), search_text=query.query, limit=query.limit,
                               order_by="popularity", sort_order="desc")
        return body.get("seriess") or []   # 'seriess' 는 FRED 응답 키 그대로

    @staticmethod
    def transform_data(query: FredSeriesSearchQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredSeriesSearchData]:
        return [FredSeriesSearchData.model_validate(d) for d in data]
