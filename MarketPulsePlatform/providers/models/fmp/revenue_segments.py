"""FMP 부문별 매출 — /revenue-product-segmentation · /revenue-geographic-segmentation (세로형으로 편다).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.revenue_segments import RevenueSegmentsData, RevenueSegmentsQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import SEGMENT_PATHS, check, segment_rows, url


class FmpRevenueSegmentsQueryParams(RevenueSegmentsQueryParams):
    """FMP RevenueSegments Query."""


class FmpRevenueSegmentsData(RevenueSegmentsData):
    """FMP RevenueSegments Data."""

    fiscal_year: Optional[int] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간")


class FmpRevenueSegmentsFetcher(ApiFetcher[FmpRevenueSegmentsQueryParams, list[FmpRevenueSegmentsData]]):
    """FMP RevenueSegments Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpRevenueSegmentsQueryParams:
        return FmpRevenueSegmentsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpRevenueSegmentsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        symbol = query.symbol.upper()
        body = await http.amake_json_request(url(SEGMENT_PATHS[query.segment_type]), timeout=30,
                                             params={"symbol": symbol, "period": query.period, "structure": "flat", "apikey": key})
        return segment_rows(symbol, query.segment_type, check(body))

    @staticmethod
    def transform_data(query: FmpRevenueSegmentsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpRevenueSegmentsData]:
        return [FmpRevenueSegmentsData.model_validate(d) for d in data]
