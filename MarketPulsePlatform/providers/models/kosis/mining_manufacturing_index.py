"""KOSIS 광공업 생산 · 출하 · 재고지수 (2020=100) — 산업별.

통계표: 국가데이터처 101 / DT_1F02001 '시도/산업별 광공업생산지수(2020=100)', 1975.01~ 월 · 분기 · 연.
분류1 = 시도(전국 고정), 분류2 = 산업(KSIC).
"""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.providers.models.kosis.utils.helpers import (
    INDUSTRY_CATEGORIES, MINING_MANUFACTURING_MEASURES, MINING_MANUFACTURING_REGION, MINING_MANUFACTURING_TABLE,
    PRD_SE_CHOICES, check_categories, check_choice, check_prd_se, default_range, indicator_rows, join_codes, fetch_table,
)
from MarketPulsePlatform.providers.models.kosis.series import KosisCellData, KosisPeriodParams
from MarketPulsePlatform.core.standard_models.mining_manufacturing_index import (
    MiningManufacturingIndexData, MiningManufacturingIndexQueryParams,
)


class KosisMiningManufacturingIndexQueryParams(MiningManufacturingIndexQueryParams, KosisPeriodParams):
    """KOSIS Mining & Manufacturing Index Query."""

    __json_schema_extra__ = {
        "category": {"multiple_items_allowed": True, "choices": list(INDUSTRY_CATEGORIES)},
        "measure": {"choices": list(MINING_MANUFACTURING_MEASURES)},
        "prd_se": {"choices": PRD_SE_CHOICES},
    }

    category: str = Field(default="manufacturing", description="산업 (쉼표로 여러 개, all = 전부)")
    measure: str = Field(default="production", description="production 생산 · shipment 출하 · inventory 재고")
    seasonally_adjusted: bool = Field(default=False, description="계절조정지수 (False 면 원지수)")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return check_categories(v, INDUSTRY_CATEGORIES)

    @field_validator("measure", mode="before")
    @classmethod
    def _measure(cls, v: Any) -> str:
        return check_choice("measure", v, MINING_MANUFACTURING_MEASURES, "production")

    @field_validator("prd_se", mode="before")
    @classmethod
    def _prd_se(cls, v: Any) -> str:
        return check_prd_se(v)


class KosisMiningManufacturingIndexData(MiningManufacturingIndexData, KosisCellData):
    """KOSIS Mining & Manufacturing Index Data."""

    measure: str = Field(description="production · shipment · inventory")


class KosisMiningManufacturingIndexFetcher(
    ApiFetcher[KosisMiningManufacturingIndexQueryParams, list[KosisMiningManufacturingIndexData]]
):
    """KOSIS Mining & Manufacturing Index Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KosisMiningManufacturingIndexQueryParams:
        return KosisMiningManufacturingIndexQueryParams(**default_range(params))

    @staticmethod
    async def aextract_data(query: KosisMiningManufacturingIndexQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        raw_item, sa_item = MINING_MANUFACTURING_MEASURES[query.measure]
        data = await fetch_table(
            MINING_MANUFACTURING_TABLE, query, credentials,
            itm_id=sa_item if query.seasonally_adjusted else raw_item,
            obj_l1=MINING_MANUFACTURING_REGION,
            obj_l2=join_codes(query.category, INDUSTRY_CATEGORIES),
        )
        rows = indicator_rows(data["rows"], INDUSTRY_CATEGORIES, level="category2_id",   # 분류2 = 산업
                              prd_se=query.prd_se, start=query.start_date, extra={"measure": query.measure})
        return {**data, "rows": rows}

    @staticmethod
    def transform_data(query: KosisMiningManufacturingIndexQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KosisMiningManufacturingIndexData]]:
        return MetaResult(result=[KosisMiningManufacturingIndexData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])