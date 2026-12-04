"""Yahoo 실적 추정 — earnings_estimate · revenue_estimate (기간 0q 이번 분기 · +1q 다음 분기 · 0y 올해 · +1y 내년).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.equity_estimates import EquityEstimatesData, EquityEstimatesQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import estimate_rows


class YahooEquityEstimatesQueryParams(EquityEstimatesQueryParams):
    """Yahoo EquityEstimates Query."""


class YahooEquityEstimatesData(EquityEstimatesData):
    """Yahoo EquityEstimates Data."""

    eps_year_ago: Optional[float] = Field(default=None, description="1년 전 같은 기간 EPS")
    eps_growth: Optional[float] = Field(default=None, description="EPS 성장률 추정 (비율)")
    revenue_analysts: Optional[int] = Field(default=None, description="매출 추정 애널리스트 수")
    revenue_year_ago: Optional[float] = Field(default=None, description="1년 전 같은 기간 매출")
    revenue_growth: Optional[float] = Field(default=None, description="매출 성장률 추정 (비율)")


class YahooEquityEstimatesFetcher(LocalFetcher[YahooEquityEstimatesQueryParams, list[YahooEquityEstimatesData]]):
    """Yahoo EquityEstimates Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityEstimatesQueryParams:
        return YahooEquityEstimatesQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityEstimatesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return estimate_rows(query.symbol.upper(), t.earnings_estimate, t.revenue_estimate)

    @staticmethod
    def transform_data(query: YahooEquityEstimatesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityEstimatesData]:
        return [YahooEquityEstimatesData.model_validate(d) for d in data]
