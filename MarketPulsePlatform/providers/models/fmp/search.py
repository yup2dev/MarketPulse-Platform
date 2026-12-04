"""FMP 종목 검색 — /search-symbol?query= (코드 · 이름 일부).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_search import EquitySearchData, EquitySearchQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, search_row, url


class FmpEquitySearchQueryParams(EquitySearchQueryParams):
    """FMP EquitySearch Query."""


class FmpEquitySearchData(EquitySearchData):
    """FMP EquitySearch Data."""

    exchange_name: Optional[str] = Field(default=None, description="거래소 이름")


class FmpEquitySearchFetcher(ApiFetcher[FmpEquitySearchQueryParams, list[FmpEquitySearchData]]):
    """FMP EquitySearch Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquitySearchQueryParams:
        return FmpEquitySearchQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquitySearchQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url("search-symbol"), params={"query": query.query, "limit": query.limit, "apikey": key}, timeout=30)
        return [search_row(r) for r in check(body)]

    @staticmethod
    def transform_data(query: FmpEquitySearchQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquitySearchData]:
        return [FmpEquitySearchData.model_validate(d) for d in data]
