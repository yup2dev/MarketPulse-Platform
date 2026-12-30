"""DefiLlama 스테이블코인 유통액 — 연동 통화별 (일, 달러로 환산). 표준 모델 Series 의 defillama 구현.

공식 문서: https://defillama.com/docs/api
  요청: GET stablecoins.llama.fi/stablecoincharts/all
  응답: [{date(유닉스 초), totalCirculatingUSD: {peggedUSD, peggedEUR, …}}, …]
받아 오기: 고른 통화만 세로로 펴고 기간으로 거른다
"""
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import in_range, split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.defillama.utils.helpers import SERIES, SUPPLY_URL, series_rows


class DefillamaStablecoinSupplyQueryParams(SeriesQueryParams):
    """DEFILLAMA StablecoinSupply Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — USD · EUR · JPY · KRW")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class DefillamaStablecoinSupplyData(SeriesData):
    """DEFILLAMA StablecoinSupply Data."""


class DefillamaStablecoinSupplyFetcher(ApiFetcher[DefillamaStablecoinSupplyQueryParams, list[DefillamaStablecoinSupplyData]]):
    """DEFILLAMA StablecoinSupply Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DefillamaStablecoinSupplyQueryParams:
        return DefillamaStablecoinSupplyQueryParams(**params)

    @staticmethod
    async def aextract_data(query: DefillamaStablecoinSupplyQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        rows = series_rows(await http.amake_json_request(SUPPLY_URL, timeout=60), query.symbol.split(","))
        return [r for r in rows if in_range(r["date"], query.start_date, query.end_date)]

    @staticmethod
    def transform_data(query: DefillamaStablecoinSupplyQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DefillamaStablecoinSupplyData]:
        return [DefillamaStablecoinSupplyData.model_validate(d) for d in data]
