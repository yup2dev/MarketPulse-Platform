"""FMP 애널리스트 추정 — /analyst-estimates (기간 = 회계 기간 끝 날짜).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_estimates import EquityEstimatesData, EquityEstimatesQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, estimate_row, url


class FmpEquityEstimatesQueryParams(EquityEstimatesQueryParams):
    """FMP EquityEstimates Query."""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}}

    period: str = Field(default="annual", description="주기 (annual · quarter)")
    limit: int = Field(default=10, ge=1, description="최대 기간 수")


class FmpEquityEstimatesData(EquityEstimatesData):
    """FMP EquityEstimates Data."""

    revenue_analysts: Optional[int] = Field(default=None, description="매출 추정 애널리스트 수")
    ebitda_avg: Optional[float] = Field(default=None, description="EBITDA 추정 평균")
    net_income_avg: Optional[float] = Field(default=None, description="순이익 추정 평균")


class FmpEquityEstimatesFetcher(ApiFetcher[FmpEquityEstimatesQueryParams, list[FmpEquityEstimatesData]]):
    """FMP EquityEstimates Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityEstimatesQueryParams:
        return FmpEquityEstimatesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityEstimatesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url("analyst-estimates"), timeout=30,
                                             params={"symbol": query.symbol.upper(), "period": query.period, "limit": query.limit, "apikey": key})
        return [estimate_row(r) for r in check(body)]

    @staticmethod
    def transform_data(query: FmpEquityEstimatesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityEstimatesData]:
        return [FmpEquityEstimatesData.model_validate(d) for d in data]
