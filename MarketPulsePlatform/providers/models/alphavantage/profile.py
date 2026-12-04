"""Alpha Vantage 회사 개요 — OVERVIEW (밸류에이션 값도 같이 준다).

공식 문서: https://www.alphavantage.co/documentation/ — 키: alphavantage_api_key (환경 변수 ALPHAVANTAGE_API_KEY)
"""
import asyncio
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_info import EquityInfoData, EquityInfoQueryParams
from MarketPulsePlatform.providers.models.alphavantage.utils.helpers import BASE_URL, check, profile_row


class AlphaVantageEquityInfoQueryParams(EquityInfoQueryParams):
    """Alpha Vantage EquityInfo Query."""


class AlphaVantageEquityInfoData(EquityInfoData):
    """Alpha Vantage EquityInfo Data."""

    currency: Optional[str] = Field(default=None, description="통화")
    address: Optional[str] = Field(default=None, description="주소")
    cik: Optional[str] = Field(default=None, description="SEC CIK")
    fiscal_year_end: Optional[str] = Field(default=None, description="회계연도 끝 달")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    beta: Optional[float] = Field(default=None, description="베타")
    pe_ratio: Optional[float] = Field(default=None, description="PER")
    peg_ratio: Optional[float] = Field(default=None, description="PEG")
    book_value: Optional[float] = Field(default=None, description="주당 순자산")
    dividend_per_share: Optional[float] = Field(default=None, description="주당 배당금")
    dividend_yield: Optional[float] = Field(default=None, description="배당수익률 (비율)")
    eps: Optional[float] = Field(default=None, description="EPS")
    profit_margin: Optional[float] = Field(default=None, description="순이익률 (비율)")
    operating_margin: Optional[float] = Field(default=None, description="영업이익률 (비율)")
    return_on_equity: Optional[float] = Field(default=None, description="ROE (비율)")
    return_on_assets: Optional[float] = Field(default=None, description="ROA (비율)")
    analyst_target_price: Optional[float] = Field(default=None, description="애널리스트 목표가")
    year_high: Optional[float] = Field(default=None, description="52주 최고")
    year_low: Optional[float] = Field(default=None, description="52주 최저")
    shares_outstanding: Optional[float] = Field(default=None, description="발행 주식 수")


class AlphaVantageEquityInfoFetcher(ApiFetcher[AlphaVantageEquityInfoQueryParams, list[AlphaVantageEquityInfoData]]):
    """Alpha Vantage EquityInfo Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AlphaVantageEquityInfoQueryParams:
        return AlphaVantageEquityInfoQueryParams(**params)

    @staticmethod
    async def aextract_data(query: AlphaVantageEquityInfoQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "alphavantage")
        syms = [s.strip().upper() for s in query.symbol.split(",") if s.strip()]
        bodies = await asyncio.gather(*(http.amake_json_request(BASE_URL, params={"function": "OVERVIEW", "symbol": s, "apikey": key},
                                                                timeout=30) for s in syms))
        rows = [profile_row(check(b)) for b in bodies]
        return [r for r in rows if r]

    @staticmethod
    def transform_data(query: AlphaVantageEquityInfoQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AlphaVantageEquityInfoData]:
        return [AlphaVantageEquityInfoData.model_validate(d) for d in data]
