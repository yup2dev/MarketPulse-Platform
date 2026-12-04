"""Alpha Vantage 암호화폐 이력 — DIGITAL_CURRENCY_DAILY (market 통화 기준).

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.crypto_historical import CryptoHistoricalData, CryptoHistoricalQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, CRYPTO_KEY, check, ohlc_rows


class AlphaVantageCryptoHistoricalQueryParams(CryptoHistoricalQueryParams):
    """Alpha Vantage CryptoHistorical Query."""

    market: str = Field(default="USD", min_length=3, max_length=3, description="가격 통화 (예: USD · KRW)")


class AlphaVantageCryptoHistoricalData(CryptoHistoricalData):
    """Alpha Vantage CryptoHistorical Data."""


class AlphaVantageCryptoHistoricalFetcher(ApiFetcher[AlphaVantageCryptoHistoricalQueryParams, list[AlphaVantageCryptoHistoricalData]]):
    """Alpha Vantage CryptoHistorical Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageCryptoHistoricalQueryParams:
        return AlphaVantageCryptoHistoricalQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageCryptoHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        body = check(await http.amake_json_request(BASE_URL, timeout=30, params={
            "function": "DIGITAL_CURRENCY_DAILY", "symbol": query.symbol.upper(), "market": query.market.upper(), "apikey": key}))
        return ohlc_rows(body.get(CRYPTO_KEY) or {}, query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: AlphaVantageCryptoHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageCryptoHistoricalData]:
        return [AlphaVantageCryptoHistoricalData.model_validate(d) for d in data]
