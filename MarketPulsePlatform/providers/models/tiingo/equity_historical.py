"""Tiingo 가격 이력 — 일봉(주 · 월봉은 Tiingo 가 묶어 준다), 수정 종가 · 배당 · 분할 포함.

공식 문서: https://www.tiingo.com/documentation/end-of-day — 키: tiingo_api_key (환경 변수 TIINGO_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData, EquityHistoricalQueryParams
from MarketPulsePlatform.providers.models.tiingo.utils.helpers import FREQUENCIES, PRICES_URL, price_rows


class TiingoEquityHistoricalQueryParams(EquityHistoricalQueryParams):
    """Tiingo Price History Query."""


class TiingoEquityHistoricalData(EquityHistoricalData):
    """Tiingo Price History Data."""

    adj_close: Optional[float] = Field(default=None, description="수정 종가 (배당 · 분할 반영)")
    dividend: Optional[float] = Field(default=None, description="그날 배당금")
    split_factor: Optional[float] = Field(default=None, description="그날 분할 비율 (없으면 1)")


class TiingoEquityHistoricalFetcher(ApiFetcher[TiingoEquityHistoricalQueryParams, list[TiingoEquityHistoricalData]]):
    """Tiingo Price History Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> TiingoEquityHistoricalQueryParams:
        return TiingoEquityHistoricalQueryParams(**params)

    @staticmethod
    async def aextract_data(query: TiingoEquityHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"resampleFreq": FREQUENCIES[query.interval], "token": require_key(credentials, "tiingo")}
        if query.start_date:
            params["startDate"] = query.start_date.isoformat()
        if query.end_date:
            params["endDate"] = query.end_date.isoformat()
        body = await http.amake_json_request(PRICES_URL.format(symbol=query.symbol.lower()), params=params, timeout=30)
        return price_rows(body)

    @staticmethod
    def transform_data(query: TiingoEquityHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[TiingoEquityHistoricalData]:
        return [TiingoEquityHistoricalData.model_validate(d) for d in data]
