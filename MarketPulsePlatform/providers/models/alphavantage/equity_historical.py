"""Alpha Vantage 가격 이력 — TIME_SERIES_DAILY · WEEKLY · MONTHLY (수정 전 가격).

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData, EquityHistoricalQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, SERIES, check, ohlc_rows, output_size


class AlphaVantageEquityHistoricalQueryParams(EquityHistoricalQueryParams):
    """Alpha Vantage EquityHistorical Query."""


class AlphaVantageEquityHistoricalData(EquityHistoricalData):
    """Alpha Vantage EquityHistorical Data."""


class AlphaVantageEquityHistoricalFetcher(ApiFetcher[AlphaVantageEquityHistoricalQueryParams, list[AlphaVantageEquityHistoricalData]]):
    """Alpha Vantage EquityHistorical Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageEquityHistoricalQueryParams:
        return AlphaVantageEquityHistoricalQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageEquityHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        function, key_name = SERIES[query.interval]
        params = {"function": function, "symbol": query.symbol.upper(), "outputsize": output_size(query.start_date), "apikey": key}
        body = check(await http.amake_json_request(BASE_URL, params=params, timeout=30))
        return ohlc_rows(body.get(key_name) or {}, query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: AlphaVantageEquityHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageEquityHistoricalData]:
        return [AlphaVantageEquityHistoricalData.model_validate(d) for d in data]
