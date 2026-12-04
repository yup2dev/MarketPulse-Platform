"""Yahoo 핵심 지표 — Ticker.info 의 밸류에이션 · 수익성 값 (쉼표로 여러 종목).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.key_metrics import KeyMetricsData, KeyMetricsQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import key_metrics_row, symbols


class YahooKeyMetricsQueryParams(KeyMetricsQueryParams):
    """Yahoo KeyMetrics Query."""


class YahooKeyMetricsData(KeyMetricsData):
    """Yahoo KeyMetrics Data."""

    forward_pe: Optional[float] = Field(default=None, description="PER (향후 12개월)")
    peg_ratio: Optional[float] = Field(default=None, description="PEG")
    price_to_sales: Optional[float] = Field(default=None, description="PSR")
    enterprise_value: Optional[float] = Field(default=None, description="기업가치 EV")
    ev_to_ebitda: Optional[float] = Field(default=None, description="EV/EBITDA")
    ev_to_revenue: Optional[float] = Field(default=None, description="EV/매출")
    profit_margin: Optional[float] = Field(default=None, description="순이익률 (비율)")
    operating_margin: Optional[float] = Field(default=None, description="영업이익률 (비율)")
    gross_margin: Optional[float] = Field(default=None, description="매출총이익률 (비율)")
    return_on_assets: Optional[float] = Field(default=None, description="ROA (비율)")
    current_ratio: Optional[float] = Field(default=None, description="유동비율")
    quick_ratio: Optional[float] = Field(default=None, description="당좌비율")
    payout_ratio: Optional[float] = Field(default=None, description="배당성향 (비율)")
    eps_ttm: Optional[float] = Field(default=None, description="EPS (최근 12개월)")
    eps_forward: Optional[float] = Field(default=None, description="EPS (향후 12개월)")
    book_value: Optional[float] = Field(default=None, description="주당 순자산")
    revenue_growth: Optional[float] = Field(default=None, description="매출 성장률 (비율)")
    earnings_growth: Optional[float] = Field(default=None, description="이익 성장률 (비율)")


class YahooKeyMetricsFetcher(LocalFetcher[YahooKeyMetricsQueryParams, list[YahooKeyMetricsData]]):
    """Yahoo KeyMetrics Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooKeyMetricsQueryParams:
        return YahooKeyMetricsQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooKeyMetricsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return [key_metrics_row(s, yf.Ticker(s).info or {}) for s in symbols(query.symbol)]

    @staticmethod
    def transform_data(query: YahooKeyMetricsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooKeyMetricsData]:
        return [YahooKeyMetricsData.model_validate(d) for d in data]
