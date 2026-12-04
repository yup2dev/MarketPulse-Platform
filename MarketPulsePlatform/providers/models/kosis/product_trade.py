"""KOSIS 품목별 수출입액 (SITC, 달러).

통계표: 한국무역협회 360 / DT_1R11001_FRM101 'SITC 품목별 수출입', 분류1 = SITC 품목. 원 단위가 천달러라 달러로 바꾼다.
"""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.providers.models.kosis.utils.helpers import (
    PRD_SE_CHOICES, PRODUCT_TRADE_CATEGORIES, PRODUCT_TRADE_FLOWS, PRODUCT_TRADE_PREFIX, PRODUCT_TRADE_TABLE,
    PRODUCT_TRADE_UNIT_SCALE, check_categories, check_choice, check_prd_se, default_range, indicator_rows, join_codes, fetch_table,
)
from MarketPulsePlatform.providers.models.kosis.series import KosisCellData, KosisPeriodParams
from MarketPulsePlatform.core.standard_models.product_trade import ProductTradeData, ProductTradeQueryParams


class KosisProductTradeQueryParams(ProductTradeQueryParams, KosisPeriodParams):
    """KOSIS Product Trade Query."""

    __json_schema_extra__ = {
        "category": {"multiple_items_allowed": True, "choices": list(PRODUCT_TRADE_CATEGORIES)},
        "flow": {"choices": list(PRODUCT_TRADE_FLOWS)},
        "prd_se": {"choices": PRD_SE_CHOICES},
    }

    category: str = Field(default="total", description="SITC 품목 (쉼표로 여러 개, all = 전부)")
    flow: str = Field(default="export", description="export 수출액 · import 수입액")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return check_categories(v, PRODUCT_TRADE_CATEGORIES)

    @field_validator("flow", mode="before")
    @classmethod
    def _flow(cls, v: Any) -> str:
        return check_choice("flow", v, PRODUCT_TRADE_FLOWS, "export")

    @field_validator("prd_se", mode="before")
    @classmethod
    def _prd_se(cls, v: Any) -> str:
        return check_prd_se(v)


class KosisProductTradeData(ProductTradeData, KosisCellData):
    """KOSIS Product Trade Data."""

    flow: str = Field(description="export · import")


class KosisProductTradeFetcher(ApiFetcher[KosisProductTradeQueryParams, list[KosisProductTradeData]]):
    """KOSIS Product Trade Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KosisProductTradeQueryParams:
        return KosisProductTradeQueryParams(**default_range(params))

    @staticmethod
    async def aextract_data(query: KosisProductTradeQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        data = await fetch_table(
            PRODUCT_TRADE_TABLE, query, credentials,
            itm_id=PRODUCT_TRADE_FLOWS[query.flow],
            obj_l1=join_codes(query.category, PRODUCT_TRADE_CATEGORIES, PRODUCT_TRADE_PREFIX),
        )
        rows = indicator_rows(data["rows"], PRODUCT_TRADE_CATEGORIES, prefix=PRODUCT_TRADE_PREFIX,
                              scale=PRODUCT_TRADE_UNIT_SCALE,   # 천달러 → 달러
                              prd_se=query.prd_se, start=query.start_date, extra={"flow": query.flow, "unit": "USD"})
        return {**data, "rows": rows}

    @staticmethod
    def transform_data(query: KosisProductTradeQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KosisProductTradeData]]:
        return MetaResult(result=[KosisProductTradeData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])