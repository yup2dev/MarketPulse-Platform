"""Yahoo 기관 · 펀드 보유자 — institutional_holders + mutualfund_holders.

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.equity_holders import EquityHoldersData, EquityHoldersQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import holder_rows


class YahooEquityHoldersQueryParams(EquityHoldersQueryParams):
    """Yahoo EquityHolders Query."""


class YahooEquityHoldersData(EquityHoldersData):
    """Yahoo EquityHolders Data."""

    percent_change: Optional[float] = Field(default=None, description="직전 보고 대비 보유 변화 (비율)")
    holder_type: Optional[str] = Field(default=None, description="보유자 종류 (institution · mutual_fund)")


class YahooEquityHoldersFetcher(LocalFetcher[YahooEquityHoldersQueryParams, list[YahooEquityHoldersData]]):
    """Yahoo EquityHolders Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityHoldersQueryParams:
        return YahooEquityHoldersQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityHoldersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return (holder_rows(query.symbol.upper(), t.institutional_holders, "institution")
                + holder_rows(query.symbol.upper(), t.mutualfund_holders, "mutual_fund"))

    @staticmethod
    def transform_data(query: YahooEquityHoldersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityHoldersData]:
        return [YahooEquityHoldersData.model_validate(d) for d in data]
