"""KOSIS 제조업 가동률 · 생산능력지수 — 산업별.

통계표: 국가데이터처 101 / DT_1F32001 '제조업 생산능력 및 가동률지수', 분류1 = 산업(KSIC).
생산능력지수는 계절조정 계열이 없다 (원지수와 같은 코드).
"""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.providers.models.kosis.utils.helpers import (
    CAPACITY_UTILIZATION_MEASURES, CAPACITY_UTILIZATION_TABLE, INDUSTRY_CATEGORIES, PRD_SE_CHOICES,
    check_categories, check_choice, check_prd_se, default_range, indicator_rows, join_codes, fetch_table,
)
from MarketPulsePlatform.providers.models.kosis.series import KosisCellData, KosisPeriodParams
from MarketPulsePlatform.core.standard_models.capacity_utilization import (
    CapacityUtilizationData, CapacityUtilizationQueryParams,
)


class KosisCapacityUtilizationQueryParams(CapacityUtilizationQueryParams, KosisPeriodParams):
    """KOSIS Capacity Utilization Query."""

    __json_schema_extra__ = {
        "category": {"multiple_items_allowed": True, "choices": list(INDUSTRY_CATEGORIES)},
        "measure": {"choices": list(CAPACITY_UTILIZATION_MEASURES)},
        "prd_se": {"choices": PRD_SE_CHOICES},
    }

    category: str = Field(default="manufacturing", description="산업 (쉼표로 여러 개, all = 전부)")
    measure: str = Field(default="utilization", description="utilization 가동률 · capacity 생산능력")
    seasonally_adjusted: bool = Field(default=False, description="계절조정지수 (가동률만, False 면 원지수)")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return check_categories(v, INDUSTRY_CATEGORIES)

    @field_validator("measure", mode="before")
    @classmethod
    def _measure(cls, v: Any) -> str:
        return check_choice("measure", v, CAPACITY_UTILIZATION_MEASURES, "utilization")

    @field_validator("prd_se", mode="before")
    @classmethod
    def _prd_se(cls, v: Any) -> str:
        return check_prd_se(v)


class KosisCapacityUtilizationData(CapacityUtilizationData, KosisCellData):
    """KOSIS Capacity Utilization Data."""

    measure: str = Field(description="utilization · capacity")


class KosisCapacityUtilizationFetcher(ApiFetcher[KosisCapacityUtilizationQueryParams, list[KosisCapacityUtilizationData]]):
    """KOSIS Capacity Utilization Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KosisCapacityUtilizationQueryParams:
        return KosisCapacityUtilizationQueryParams(**default_range(params))

    @staticmethod
    async def aextract_data(query: KosisCapacityUtilizationQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        raw_item, sa_item = CAPACITY_UTILIZATION_MEASURES[query.measure]
        data = await fetch_table(
            CAPACITY_UTILIZATION_TABLE, query, credentials,
            itm_id=sa_item if query.seasonally_adjusted else raw_item,
            obj_l1=join_codes(query.category, INDUSTRY_CATEGORIES),
        )
        rows = indicator_rows(data["rows"], INDUSTRY_CATEGORIES, prd_se=query.prd_se, start=query.start_date,
                              extra={"measure": query.measure})
        return {**data, "rows": rows}

    @staticmethod
    def transform_data(query: KosisCapacityUtilizationQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KosisCapacityUtilizationData]]:
        return MetaResult(result=[KosisCapacityUtilizationData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])