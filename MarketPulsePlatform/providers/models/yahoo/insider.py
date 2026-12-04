"""Yahoo 내부자 — insider_transactions (거래) · insider_purchases (최근 6개월 요약) · insider_roster_holders (보유 현황).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.insider_trading import InsiderTradingData, InsiderTradingQueryParams
from MarketPulsePlatform.core.standard_models.insider_trading_summary import InsiderTradingSummaryData, InsiderTradingSummaryQueryParams
from MarketPulsePlatform.core.standard_models.insider_holders import InsiderHoldersData, InsiderHoldersQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import insider_holder_rows, insider_rows, insider_summary_rows


class YahooInsiderTradingQueryParams(InsiderTradingQueryParams):
    """Yahoo InsiderTrading Query."""


class YahooInsiderTradingData(InsiderTradingData):
    """Yahoo InsiderTrading Data."""

    ownership: Optional[str] = Field(default=None, description="보유 형태 (D 직접 · I 간접)")
    text: Optional[str] = Field(default=None, description="거래 설명")
    url: Optional[str] = Field(default=None, description="링크")


class YahooInsiderTradingFetcher(LocalFetcher[YahooInsiderTradingQueryParams, list[YahooInsiderTradingData]]):
    """Yahoo InsiderTrading Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooInsiderTradingQueryParams:
        return YahooInsiderTradingQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooInsiderTradingQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return insider_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).insider_transactions, query.limit)

    @staticmethod
    def transform_data(query: YahooInsiderTradingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooInsiderTradingData]:
        return [YahooInsiderTradingData.model_validate(d) for d in data]


class YahooInsiderTradingSummaryQueryParams(InsiderTradingSummaryQueryParams):
    """Yahoo InsiderTradingSummary Query."""


class YahooInsiderTradingSummaryData(InsiderTradingSummaryData):
    """Yahoo InsiderTradingSummary Data."""


class YahooInsiderTradingSummaryFetcher(LocalFetcher[YahooInsiderTradingSummaryQueryParams, list[YahooInsiderTradingSummaryData]]):
    """Yahoo InsiderTradingSummary Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooInsiderTradingSummaryQueryParams:
        return YahooInsiderTradingSummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooInsiderTradingSummaryQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return insider_summary_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).insider_purchases)

    @staticmethod
    def transform_data(query: YahooInsiderTradingSummaryQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooInsiderTradingSummaryData]:
        return [YahooInsiderTradingSummaryData.model_validate(d) for d in data]


class YahooInsiderHoldersQueryParams(InsiderHoldersQueryParams):
    """Yahoo InsiderHolders Query."""


class YahooInsiderHoldersData(InsiderHoldersData):
    """Yahoo InsiderHolders Data."""

    url: Optional[str] = Field(default=None, description="링크")


class YahooInsiderHoldersFetcher(LocalFetcher[YahooInsiderHoldersQueryParams, list[YahooInsiderHoldersData]]):
    """Yahoo InsiderHolders Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooInsiderHoldersQueryParams:
        return YahooInsiderHoldersQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooInsiderHoldersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return insider_holder_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).insider_roster_holders)

    @staticmethod
    def transform_data(query: YahooInsiderHoldersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooInsiderHoldersData]:
        return [YahooInsiderHoldersData.model_validate(d) for d in data]
