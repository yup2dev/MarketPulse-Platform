"""FMP 회사 개요 — /profile?symbol= (종목마다 요청 하나, 동시에).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
import asyncio
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_info import EquityInfoData, EquityInfoQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, profile_row, symbols, url


class FmpEquityInfoQueryParams(EquityInfoQueryParams):
    """FMP EquityInfo Query."""


class FmpEquityInfoData(EquityInfoData):
    """FMP EquityInfo Data."""

    currency: Optional[str] = Field(default=None, description="통화")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    beta: Optional[float] = Field(default=None, description="베타")
    cik: Optional[str] = Field(default=None, description="SEC CIK")
    isin: Optional[str] = Field(default=None, description="ISIN")
    ipo_date: Optional[date_type] = Field(default=None, description="상장일")
    image: Optional[str] = Field(default=None, description="로고 이미지")
    address: Optional[str] = Field(default=None, description="주소")
    city: Optional[str] = Field(default=None, description="도시")
    state: Optional[str] = Field(default=None, description="주")
    phone: Optional[str] = Field(default=None, description="전화")


class FmpEquityInfoFetcher(ApiFetcher[FmpEquityInfoQueryParams, list[FmpEquityInfoData]]):
    """FMP EquityInfo Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityInfoQueryParams:
        return FmpEquityInfoQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityInfoQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        bodies = await asyncio.gather(*(http.amake_json_request(url("profile"), params={"symbol": s, "apikey": key}, timeout=30)
                                        for s in symbols(query.symbol)))
        return [profile_row(r) for body in bodies for r in check(body)]

    @staticmethod
    def transform_data(query: FmpEquityInfoQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityInfoData]:
        return [FmpEquityInfoData.model_validate(d) for d in data]
