"""Alpha Vantage 환율 이력 — FX_DAILY (일별 시가 · 고가 · 저가 · 종가).

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.currency_historical import CurrencyHistoricalData, CurrencyHistoricalQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, FX_KEY, check, ohlc_rows, output_size


class AlphaVantageCurrencyHistoricalQueryParams(CurrencyHistoricalQueryParams):
    """Alpha Vantage CurrencyHistorical Query."""


class AlphaVantageCurrencyHistoricalData(CurrencyHistoricalData):
    """Alpha Vantage CurrencyHistorical Data."""


class AlphaVantageCurrencyHistoricalFetcher(ApiFetcher[AlphaVantageCurrencyHistoricalQueryParams, list[AlphaVantageCurrencyHistoricalData]]):
    """Alpha Vantage CurrencyHistorical Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageCurrencyHistoricalQueryParams:
        return AlphaVantageCurrencyHistoricalQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageCurrencyHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        body = check(await http.amake_json_request(BASE_URL, timeout=30, params={
            "function": "FX_DAILY", "from_symbol": query.base, "to_symbol": query.quote, "outputsize": output_size(query.start_date), "apikey": key}))
        return ohlc_rows(body.get(FX_KEY) or {}, query.start_date, query.end_date, volume=False)

    @staticmethod
    def transform_data(query: AlphaVantageCurrencyHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageCurrencyHistoricalData]:
        return [AlphaVantageCurrencyHistoricalData.model_validate(d) for d in data]
