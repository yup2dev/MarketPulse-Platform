"""Alpha Vantage 환율 — 날짜가 없으면 CURRENCY_EXCHANGE_RATE (실시간), 있으면 FX_DAILY 에서 그날 이전 마지막 종가.

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.fx_rate import FxRateData, FxRateQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, FX_KEY, check, fx_rate_on, fx_rate_row, output_size


class AlphaVantageFxRateQueryParams(FxRateQueryParams):
    """Alpha Vantage FxRate Query."""


class AlphaVantageFxRateData(FxRateData):
    """Alpha Vantage FxRate Data."""

    bid: Optional[float] = Field(default=None, description="매수 호가")
    ask: Optional[float] = Field(default=None, description="매도 호가")


class AlphaVantageFxRateFetcher(ApiFetcher[AlphaVantageFxRateQueryParams, list[AlphaVantageFxRateData]]):
    """Alpha Vantage FxRate Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageFxRateQueryParams:
        return AlphaVantageFxRateQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageFxRateQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        if query.date is None:
            body = check(await http.amake_json_request(BASE_URL, timeout=30, params={
                "function": "CURRENCY_EXCHANGE_RATE", "from_currency": query.base, "to_currency": query.quote, "apikey": key}))
            row = fx_rate_row(query.base, query.quote, body)
        else:
            body = check(await http.amake_json_request(BASE_URL, timeout=30, params={
                "function": "FX_DAILY", "from_symbol": query.base, "to_symbol": query.quote, "outputsize": output_size(query.date), "apikey": key}))
            row = fx_rate_on(query.base, query.quote, body.get(FX_KEY) or {}, query.date)
        return [row] if row else []

    @staticmethod
    def transform_data(query: AlphaVantageFxRateQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageFxRateData]:
        return [AlphaVantageFxRateData.model_validate(d) for d in data]
