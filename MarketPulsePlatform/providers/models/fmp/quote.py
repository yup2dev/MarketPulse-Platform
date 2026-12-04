"""FMP 시세 — /batch-quote?symbols= (쉼표로 여러 종목 한 번에).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteData, EquityQuoteQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, quote_row, symbols, url


class FmpEquityQuoteQueryParams(EquityQuoteQueryParams):
    """FMP EquityQuote Query."""


class FmpEquityQuoteData(EquityQuoteData):
    """FMP EquityQuote Data."""

    change: Optional[float] = Field(default=None, description="전일 대비")
    open: Optional[float] = Field(default=None, description="시가")
    previous_close: Optional[float] = Field(default=None, description="전일 종가")
    day_high: Optional[float] = Field(default=None, description="고가")
    day_low: Optional[float] = Field(default=None, description="저가")
    year_high: Optional[float] = Field(default=None, description="52주 최고")
    year_low: Optional[float] = Field(default=None, description="52주 최저")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    exchange: Optional[str] = Field(default=None, description="거래소")
    price_avg_50: Optional[float] = Field(default=None, description="50일 평균가")
    price_avg_200: Optional[float] = Field(default=None, description="200일 평균가")


class FmpEquityQuoteFetcher(ApiFetcher[FmpEquityQuoteQueryParams, list[FmpEquityQuoteData]]):
    """FMP EquityQuote Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityQuoteQueryParams:
        return FmpEquityQuoteQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityQuoteQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        rows = check(await http.amake_json_request(url("batch-quote"), params={"symbols": ",".join(symbols(query.symbol)), "apikey": key}, timeout=30))
        return [quote_row(r) for r in rows]

    @staticmethod
    def transform_data(query: FmpEquityQuoteQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityQuoteData]:
        return [FmpEquityQuoteData.model_validate(d) for d in data]
