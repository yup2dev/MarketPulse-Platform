"""FMP 등락 상위 — /most-actives · /biggest-gainers · /biggest-losers (미국 시장, 장중 갱신).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.equity_active import EquityActiveData, EquityActiveQueryParams
from MarketPulsePlatform.core.standard_models.equity_gainers import EquityGainersData, EquityGainersQueryParams
from MarketPulsePlatform.core.standard_models.equity_losers import EquityLosersData, EquityLosersQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import MOVER_PATHS, check, mover_row, url


class FmpEquityActiveQueryParams(EquityActiveQueryParams):
    """FMP EquityActive Query."""


class FmpEquityActiveData(EquityActiveData):
    """FMP EquityActive Data."""

    exchange: Optional[str] = Field(default=None, description="거래소")


class FmpEquityActiveFetcher(ApiFetcher[FmpEquityActiveQueryParams, list[FmpEquityActiveData]]):
    """FMP EquityActive Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityActiveQueryParams:
        return FmpEquityActiveQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityActiveQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(MOVER_PATHS["EquityActive"]), params={"apikey": key}, timeout=30)
        return [mover_row(r) for r in check(body)][: query.limit]

    @staticmethod
    def transform_data(query: FmpEquityActiveQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityActiveData]:
        return [FmpEquityActiveData.model_validate(d) for d in data]


class FmpEquityGainersQueryParams(EquityGainersQueryParams):
    """FMP EquityGainers Query."""


class FmpEquityGainersData(EquityGainersData):
    """FMP EquityGainers Data."""

    exchange: Optional[str] = Field(default=None, description="거래소")


class FmpEquityGainersFetcher(ApiFetcher[FmpEquityGainersQueryParams, list[FmpEquityGainersData]]):
    """FMP EquityGainers Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityGainersQueryParams:
        return FmpEquityGainersQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityGainersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(MOVER_PATHS["EquityGainers"]), params={"apikey": key}, timeout=30)
        return [mover_row(r) for r in check(body)][: query.limit]

    @staticmethod
    def transform_data(query: FmpEquityGainersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityGainersData]:
        return [FmpEquityGainersData.model_validate(d) for d in data]


class FmpEquityLosersQueryParams(EquityLosersQueryParams):
    """FMP EquityLosers Query."""


class FmpEquityLosersData(EquityLosersData):
    """FMP EquityLosers Data."""

    exchange: Optional[str] = Field(default=None, description="거래소")


class FmpEquityLosersFetcher(ApiFetcher[FmpEquityLosersQueryParams, list[FmpEquityLosersData]]):
    """FMP EquityLosers Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpEquityLosersQueryParams:
        return FmpEquityLosersQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpEquityLosersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(MOVER_PATHS["EquityLosers"]), params={"apikey": key}, timeout=30)
        return [mover_row(r) for r in check(body)][: query.limit]

    @staticmethod
    def transform_data(query: FmpEquityLosersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpEquityLosersData]:
        return [FmpEquityLosersData.model_validate(d) for d in data]
