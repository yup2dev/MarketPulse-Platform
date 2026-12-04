"""EIA 주간 석유 현황 (재고 · 생산 · 수입 · 정제 가동률) — 분류(category)마다 계열 하나를 /v2/seriesid/{ID} 로 받아 세로형으로 잇는다.

분류표: utils/helpers.PETROLEUM (분류 → EIA 계열 ID). category 는 쉼표로 여러 개, all = 전부.
공식 문서: https://www.eia.gov/opendata/documentation.php — 키: eia_api_key (환경 변수 EIA_API_KEY)
"""
import asyncio
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.petroleum_status_report import PetroleumStatusReportData, PetroleumStatusReportQueryParams
from MarketPulsePlatform.providers.models.eia.utils.helpers import PETROLEUM, SERIES_URL, categories, check, observation_rows


class EiaPetroleumStatusReportQueryParams(PetroleumStatusReportQueryParams):
    """EIA PetroleumStatusReport Query."""

    __json_schema_extra__ = {"category": {"choices": ["all", *PETROLEUM], "multiple_items_allowed": True}}

    category: str = Field(default="all", description="분류 (쉼표로 여러 개, all = 전부)")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return ",".join(categories(v, PETROLEUM))


class EiaPetroleumStatusReportData(PetroleumStatusReportData):
    """EIA PetroleumStatusReport Data."""

    symbol: Optional[str] = Field(default=None, description="EIA 계열 ID")
    name: Optional[str] = Field(default=None, description="계열 설명")


class EiaPetroleumStatusReportFetcher(ApiFetcher[EiaPetroleumStatusReportQueryParams, list[EiaPetroleumStatusReportData]]):
    """EIA PetroleumStatusReport Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> EiaPetroleumStatusReportQueryParams:
        return EiaPetroleumStatusReportQueryParams(**params)

    @staticmethod
    async def aextract_data(query: EiaPetroleumStatusReportQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "eia")
        names = query.category.split(",")
        start = query.start_date.isoformat() if query.start_date else None
        end = query.end_date.isoformat() if query.end_date else None
        bodies = await asyncio.gather(*(http.amake_json_request(SERIES_URL.format(series_id=PETROLEUM[c]), params={"api_key": key}, timeout=30)
                                        for c in names))
        return [{**row, "category": c} for c, body in zip(names, bodies) for row in observation_rows(PETROLEUM[c], check(body), start, end)]

    @staticmethod
    def transform_data(query: EiaPetroleumStatusReportQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[EiaPetroleumStatusReportData]:
        return [EiaPetroleumStatusReportData.model_validate(d) for d in data]
