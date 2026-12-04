"""Yahoo 시세 — Ticker.info 의 정규장 가격 (쉼표로 여러 종목).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteData, EquityQuoteQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import quote_row, symbols


class YahooEquityQuoteQueryParams(EquityQuoteQueryParams):
    """Yahoo EquityQuote Query."""


class YahooEquityQuoteData(EquityQuoteData):
    """Yahoo EquityQuote Data."""

    currency: Optional[str] = Field(default=None, description="통화")
    previous_close: Optional[float] = Field(default=None, description="전일 종가")
    open: Optional[float] = Field(default=None, description="시가")
    day_high: Optional[float] = Field(default=None, description="고가")
    day_low: Optional[float] = Field(default=None, description="저가")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    year_high: Optional[float] = Field(default=None, description="52주 최고")
    year_low: Optional[float] = Field(default=None, description="52주 최저")
    exchange: Optional[str] = Field(default=None, description="거래소")


class YahooEquityQuoteFetcher(LocalFetcher[YahooEquityQuoteQueryParams, list[YahooEquityQuoteData]]):
    """Yahoo EquityQuote Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityQuoteQueryParams:
        return YahooEquityQuoteQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityQuoteQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return [quote_row(s, yf.Ticker(s).info or {}) for s in symbols(query.symbol)]

    @staticmethod
    def transform_data(query: YahooEquityQuoteQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityQuoteData]:
        return [YahooEquityQuoteData.model_validate(d) for d in data]
