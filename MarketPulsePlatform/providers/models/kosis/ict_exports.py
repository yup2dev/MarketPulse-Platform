"""KOSIS IT 품목별 수출액 (월간, 달러).

통계표: 과학기술정보통신부 127 / DT_092_115_2009_S023 'IT산업 수출입 동향', 분류1 = IT 품목.
"""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.providers.models.kosis.utils.helpers import (
    ICT_EXPORTS_CATEGORIES, ICT_EXPORTS_ITEM, ICT_EXPORTS_PREFIX, ICT_EXPORTS_TABLE,
    check_categories, default_range, indicator_rows, join_codes, fetch_table,
)
from MarketPulsePlatform.providers.models.kosis.series import KosisCellData, KosisPeriodParams
from MarketPulsePlatform.core.standard_models.ict_exports import IctExportsData, IctExportsQueryParams


class KosisIctExportsQueryParams(IctExportsQueryParams, KosisPeriodParams):
    """KOSIS ICT Exports Query — 월간만."""

    __json_schema_extra__ = {
        "category": {"multiple_items_allowed": True, "choices": list(ICT_EXPORTS_CATEGORIES)},
        "prd_se": {"choices": ["M"]},
    }

    category: str = Field(default="semiconductor", description="IT 품목 (쉼표로 여러 개, all = 전부)")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return check_categories(v, ICT_EXPORTS_CATEGORIES)

    @field_validator("prd_se", mode="before")
    @classmethod
    def _monthly_only(cls, v: Any) -> str:
        if str(v or "M").upper() != "M":
            raise ValueError(f"Invalid prd_se: {v}. Available: M")
        return "M"


class KosisIctExportsData(IctExportsData, KosisCellData):
    """KOSIS ICT Exports Data."""


class KosisIctExportsFetcher(ApiFetcher[KosisIctExportsQueryParams, list[KosisIctExportsData]]):
    """KOSIS ICT Exports Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KosisIctExportsQueryParams:
        return KosisIctExportsQueryParams(**default_range(params))

    @staticmethod
    async def aextract_data(query: KosisIctExportsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        data = await fetch_table(
            ICT_EXPORTS_TABLE, query, credentials,
            itm_id=ICT_EXPORTS_ITEM,
            obj_l1=join_codes(query.category, ICT_EXPORTS_CATEGORIES, ICT_EXPORTS_PREFIX),
        )
        rows = indicator_rows(data["rows"], ICT_EXPORTS_CATEGORIES, prefix=ICT_EXPORTS_PREFIX, prd_se="M",
                              start=query.start_date, extra={"item_name": "수출액", "unit": "USD"})
        return {**data, "rows": rows}

    @staticmethod
    def transform_data(query: KosisIctExportsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KosisIctExportsData]]:
        return MetaResult(result=[KosisIctExportsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])