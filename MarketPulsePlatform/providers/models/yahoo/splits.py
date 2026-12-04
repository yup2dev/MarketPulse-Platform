"""Yahoo 주식 분할 이력 — Ticker.splits (분할일 → 비율).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.historical_splits import HistoricalSplitsData, HistoricalSplitsQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import series_rows


class YahooHistoricalSplitsQueryParams(HistoricalSplitsQueryParams):
    """Yahoo HistoricalSplits Query."""


class YahooHistoricalSplitsData(HistoricalSplitsData):
    """Yahoo HistoricalSplits Data."""


class YahooHistoricalSplitsFetcher(LocalFetcher[YahooHistoricalSplitsQueryParams, list[YahooHistoricalSplitsData]]):
    """Yahoo HistoricalSplits Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooHistoricalSplitsQueryParams:
        return YahooHistoricalSplitsQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooHistoricalSplitsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return series_rows(yf.Ticker(query.symbol.upper()).splits, "ratio", query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: YahooHistoricalSplitsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooHistoricalSplitsData]:
        return [YahooHistoricalSplitsData.model_validate(d) for d in data]
