"""FRED 테마 — 통계 몇 개를 맞대어 이야기 하나로 만든 시계열. 표준 모델 ThemeSeries 의 fred 구현.

공식 문서: https://fred.stlouisfed.org/docs/api/fred/series_observations.html
받아 오기: 계열마다 관측치를 받아 같은 분기끼리 맞추고 단위를 달러(또는 %)로 맞춘다 (utils/themes)
  theme=custom 이면 계열 · 계산을 직접 고른다 — 설정의 '테마 만들기' 가 이 값을 내 위젯의 고정 파라미터로 저장한다
"""
from typing import Any, Literal, Optional

from pydantic import Field, field_validator, model_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.theme_series import ThemeSeriesData, ThemeSeriesQueryParams
from MarketPulsePlatform.providers.models.fred.utils.themes import (
    CUSTOM, MEASURE_CHOICES, PERIOD_CHOICES, THEME_CHOICES, custom_table, split_series, theme_table, theme_values,
)


class FredThemeSeriesQueryParams(ThemeSeriesQueryParams):
    """FRED ThemeSeries Query."""

    __json_schema_extra__ = {
        "theme": {"choices": THEME_CHOICES}, "measure": {"choices": MEASURE_CHOICES}, "period": {"choices": PERIOD_CHOICES},
        "symbols": {"multiple_items_allowed": True},
    }

    theme: Literal["interest_vs_defense", "federal_debt", "it_investment", "custom"] = Field(
        default="interest_vs_defense",
        description="interest_vs_defense 연방정부 이자 지출 대 국방비 · federal_debt 연방정부 부채 · "
                    "it_investment IT 장비 · 소프트웨어 투자 ÷ GDP · custom 아래 파라미터로 직접")
    symbols: str = Field(default="", description="custom — FRED 계열 ID (쉼표로, 6개까지)")
    measure: Literal["value", "ratio", "yoy"] = Field(
        default="value", description="custom — value 값 그대로 · ratio 첫째 ÷ 둘째 계열 (%) · yoy 전년 대비 (%)")
    period: Literal["quarter", "annual"] = Field(default="quarter", description="custom — quarter 분기 평균 · annual 연 평균")

    @field_validator("symbols", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_series(v))

    @model_validator(mode="after")
    def _custom(self) -> "FredThemeSeriesQueryParams":
        count = len(split_series(self.symbols))
        if self.theme == CUSTOM and not count:
            raise ValueError("계열을 하나 이상 골라 주세요")
        if self.theme == CUSTOM and self.measure == "ratio" and count != 2:
            raise ValueError("A ÷ B 는 계열을 정확히 두 개 골라 주세요")
        return self


class FredThemeSeriesData(ThemeSeriesData):
    """FRED ThemeSeries Data."""


class FredThemeSeriesFetcher(ApiFetcher[FredThemeSeriesQueryParams, list[FredThemeSeriesData]]):
    """FRED ThemeSeries Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredThemeSeriesQueryParams:
        return FredThemeSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredThemeSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        api_key = require_key(credentials, "fred")
        if query.theme == CUSTOM:
            return await custom_table(split_series(query.symbols), query.measure, query.period, api_key)
        return theme_table(query.theme, await theme_values(query.theme, api_key))

    @staticmethod
    def transform_data(query: FredThemeSeriesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredThemeSeriesData]]:
        return MetaResult(result=[FredThemeSeriesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
