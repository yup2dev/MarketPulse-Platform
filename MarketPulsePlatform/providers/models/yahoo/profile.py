"""Yahoo 회사 개요 — Ticker.info (쉼표로 여러 종목).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.equity_info import EquityInfoData, EquityInfoQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import profile_row, symbols


class YahooEquityInfoQueryParams(EquityInfoQueryParams):
    """Yahoo EquityInfo Query."""


class YahooEquityInfoData(EquityInfoData):
    """Yahoo EquityInfo Data."""

    city: Optional[str] = Field(default=None, description="도시")
    state: Optional[str] = Field(default=None, description="주")
    address: Optional[str] = Field(default=None, description="주소")
    phone: Optional[str] = Field(default=None, description="전화")
    currency: Optional[str] = Field(default=None, description="통화")
    market_cap: Optional[float] = Field(default=None, description="시가총액")


class YahooEquityInfoFetcher(LocalFetcher[YahooEquityInfoQueryParams, list[YahooEquityInfoData]]):
    """Yahoo EquityInfo Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityInfoQueryParams:
        return YahooEquityInfoQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityInfoQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return [profile_row(s, yf.Ticker(s).info or {}) for s in symbols(query.symbol)]

    @staticmethod
    def transform_data(query: YahooEquityInfoQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityInfoData]:
        return [YahooEquityInfoData.model_validate(d) for d in data]
