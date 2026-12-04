"""FMP 지수 구성 종목 — /sp500-constituent · /nasdaq-constituent · /dowjones-constituent.

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.index_constituents import IndexConstituentsData, IndexConstituentsQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import INDEX_PATHS, check, index_row, url


class FmpIndexConstituentsQueryParams(IndexConstituentsQueryParams):
    """FMP IndexConstituents Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(INDEX_PATHS)}}

    @field_validator("symbol", mode="before")
    @classmethod
    def _index(cls, v: Any) -> str:
        name = str(v or "").strip().lower()
        if name not in INDEX_PATHS:
            raise ValueError(f"fmp 지수는 {', '.join(INDEX_PATHS)} 만: {v}")
        return name


class FmpIndexConstituentsData(IndexConstituentsData):
    """FMP IndexConstituents Data."""

    sub_sector: Optional[str] = Field(default=None, description="세부 산업")
    headquarter: Optional[str] = Field(default=None, description="본사")
    date_first_added: Optional[date_type] = Field(default=None, description="편입일")
    cik: Optional[str] = Field(default=None, description="SEC CIK")


class FmpIndexConstituentsFetcher(ApiFetcher[FmpIndexConstituentsQueryParams, list[FmpIndexConstituentsData]]):
    """FMP IndexConstituents Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpIndexConstituentsQueryParams:
        return FmpIndexConstituentsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpIndexConstituentsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(INDEX_PATHS[query.symbol]), params={"apikey": key}, timeout=30)
        return [index_row(r) for r in check(body)]

    @staticmethod
    def transform_data(query: FmpIndexConstituentsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpIndexConstituentsData]:
        return [FmpIndexConstituentsData.model_validate(d) for d in data]
