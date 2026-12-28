"""SEC 테마 — 여러 회사의 공시 값을 달력 분기로 맞춰 합친 시계열. 표준 모델 ThemeSeries 의 sec 구현.

공식 문서: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
  요청: GET https://data.sec.gov/api/xbrl/companyconcept/CIK##########/us-gaap/<태그>.json — 회사 · 태그마다 한 번 (없는 태그는 404)
  응답: units[단위] = [{start?, end, val, fy, fp, form, filed}, …] (companyfacts 의 태그 하나와 같은 꼴)
받아 오기: 회사마다 결산월이 달라 기간의 가운데 날로 달력 분기를 정하고, 모든 회사가 보고한 분기만 합친다 (utils/themes)
  theme=custom 이면 회사 · 항목 · 계산을 직접 고른다 — 설정의 '테마 만들기' 가 이 값을 내 위젯의 고정 파라미터로 저장한다
"""
from typing import Any, Literal, Optional

from pydantic import Field, field_validator, model_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.core.standard_models.theme_series import ThemeSeriesData, ThemeSeriesQueryParams
from MarketPulsePlatform.providers.models.sec.utils.themes import (
    CUSTOM, ITEM_CHOICES, ITEMS, MEASURE_CHOICES, PERIOD_CHOICES, THEME_CHOICES, custom_table, is_balance, split_symbols, theme_quarters, theme_table,
)


class SecThemeSeriesQueryParams(ThemeSeriesQueryParams):
    """SEC ThemeSeries Query."""

    __json_schema_extra__ = {
        "theme": {"choices": THEME_CHOICES}, "item": {"choices": ITEM_CHOICES}, "base_item": {"choices": ITEM_CHOICES},
        "measure": {"choices": MEASURE_CHOICES}, "period": {"choices": PERIOD_CHOICES},
        "symbols": {"multiple_items_allowed": True}, "base_symbols": {"multiple_items_allowed": True},
    }

    theme: Literal["hyperscaler_capex", "hyperscaler_cash", "ai_chip_revenue", "custom"] = Field(
        default="hyperscaler_capex",
        description="hyperscaler_capex 하이퍼스케일러 5사 연간 설비투자 + 내년까지 추정 · hyperscaler_cash 설비투자 ÷ 영업현금흐름 (분기) · "
                    "ai_chip_revenue AI 반도체 4사 분기 매출 · custom 아래 파라미터로 직접")
    symbols: str = Field(default="", description="custom — 미국 상장 종목 (쉼표로, 10개까지)")
    item: str = Field(default="Revenue", description="custom — 재무 항목 (A)")
    measure: Literal["stack", "total", "ratio", "yoy"] = Field(
        default="stack", description="custom — stack 회사별로 쌓기 · total 합계 · ratio A ÷ B (%) · yoy 합계의 전년 대비 (%)")
    base_symbols: str = Field(default="", description="custom, ratio 의 B — 종목 (비우면 A 와 같은 회사)")
    base_item: Optional[str] = Field(default=None, description="custom, ratio 의 B — 재무 항목")
    period: Literal["quarter", "annual"] = Field(default="quarter", description="custom — quarter 분기 · annual 연간 (달력 연도)")
    projection: bool = Field(default=False, description="custom — 내년까지 추정 붙이기 (annual 의 stack · total, 잔액이 아닌 항목)")

    @field_validator("symbols", "base_symbols", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_symbols(v))

    @field_validator("item", "base_item")
    @classmethod
    def _item(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ITEMS:
            raise ValueError(f"'{v}' 은(는) 고를 수 없는 항목입니다 — {', '.join(ITEMS)}")
        return v

    @model_validator(mode="after")
    def _custom(self) -> "SecThemeSeriesQueryParams":
        if self.theme != CUSTOM:
            return self
        if not self.symbols:
            raise ValueError("회사를 하나 이상 골라 주세요")
        if self.measure == "ratio" and not self.base_item:
            raise ValueError("나눌 항목(B)을 골라 주세요")
        if self.projection and (self.period != "annual" or self.measure not in ("stack", "total") or is_balance(self.item)):
            raise ValueError("추정은 연간의 회사별 · 합계에서, 매출 · 설비투자처럼 기간 동안 쌓이는 항목에만 붙일 수 있습니다")
        return self


class SecThemeSeriesData(ThemeSeriesData):
    """SEC ThemeSeries Data."""


class SecThemeSeriesFetcher(ApiFetcher[SecThemeSeriesQueryParams, list[SecThemeSeriesData]]):
    """SEC ThemeSeries Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SecThemeSeriesQueryParams:
        return SecThemeSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SecThemeSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        if query.theme == CUSTOM:
            return await custom_table(split_symbols(query.symbols), query.item, query.measure, query.period,
                                      split_symbols(query.base_symbols), query.base_item, query.projection)
        return theme_table(query.theme, await theme_quarters(query.theme))

    @staticmethod
    def transform_data(query: SecThemeSeriesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[SecThemeSeriesData]]:
        return MetaResult(result=[SecThemeSeriesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
