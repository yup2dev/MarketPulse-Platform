"""Alpha Vantage 시세 — GLOBAL_QUOTE (종목마다 요청 하나, 동시에).

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
import asyncio
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteData, EquityQuoteQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, check, quote_row


class AlphaVantageEquityQuoteQueryParams(EquityQuoteQueryParams):
    """Alpha Vantage EquityQuote Query."""


class AlphaVantageEquityQuoteData(EquityQuoteData):
    """Alpha Vantage EquityQuote Data."""

    open: Optional[float] = Field(default=None, description="시가")
    day_high: Optional[float] = Field(default=None, description="고가")
    day_low: Optional[float] = Field(default=None, description="저가")
    previous_close: Optional[float] = Field(default=None, description="전일 종가")
    change: Optional[float] = Field(default=None, description="전일 대비")
    latest_trading_day: Optional[date_type] = Field(default=None, description="마지막 거래일")


class AlphaVantageEquityQuoteFetcher(ApiFetcher[AlphaVantageEquityQuoteQueryParams, list[AlphaVantageEquityQuoteData]]):
    """Alpha Vantage EquityQuote Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageEquityQuoteQueryParams:
        return AlphaVantageEquityQuoteQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageEquityQuoteQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        syms = [s.strip().upper() for s in query.symbol.split(",") if s.strip()]
        bodies = await asyncio.gather(*(http.amake_json_request(BASE_URL, params={"function": "GLOBAL_QUOTE", "symbol": s, "apikey": key},
                                                                timeout=30) for s in syms))
        rows = [quote_row(s, check(b)) for s, b in zip(syms, bodies)]
        return [r for r in rows if r]

    @staticmethod
    def transform_data(query: AlphaVantageEquityQuoteQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageEquityQuoteData]:
        return [AlphaVantageEquityQuoteData.model_validate(d) for d in data]
