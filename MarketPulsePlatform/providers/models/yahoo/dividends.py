"""Yahoo 배당 이력 — Ticker.dividends (배당락일 → 주당 배당금).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.historical_dividends import HistoricalDividendsData, HistoricalDividendsQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import series_rows


class YahooHistoricalDividendsQueryParams(HistoricalDividendsQueryParams):
    """Yahoo HistoricalDividends Query."""


class YahooHistoricalDividendsData(HistoricalDividendsData):
    """Yahoo HistoricalDividends Data."""


class YahooHistoricalDividendsFetcher(LocalFetcher[YahooHistoricalDividendsQueryParams, list[YahooHistoricalDividendsData]]):
    """Yahoo HistoricalDividends Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooHistoricalDividendsQueryParams:
        return YahooHistoricalDividendsQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooHistoricalDividendsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return series_rows(yf.Ticker(query.symbol.upper()).dividends, "amount", query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: YahooHistoricalDividendsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooHistoricalDividendsData]:
        return [YahooHistoricalDividendsData.model_validate(d) for d in data]
