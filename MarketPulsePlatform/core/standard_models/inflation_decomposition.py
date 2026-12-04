"""표준 모델 InflationDecomposition — 인플레이션 분해 — 품목별 CPI · 경직/유연 근원 · 기대인플레이션 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InflationDecompositionQueryParams(QueryParams):
    """인플레이션 분해 — 품목별 CPI · 경직/유연 근원 · 기대인플레이션"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class InflationDecompositionData(Data):
    date: date_type = Field(description="관측일")
    food: Optional[float] = Field(default=None, description="식품 CPI (지수)")
    energy: Optional[float] = Field(default=None, description="에너지 CPI (지수)")
    core_goods: Optional[float] = Field(default=None, description="식품 · 에너지 제외 상품 CPI (지수)")
    shelter: Optional[float] = Field(default=None, description="주거 CPI (지수)")
    core_services: Optional[float] = Field(default=None, description="주거 제외 서비스 CPI (지수)")
    headline: Optional[float] = Field(default=None, description="CPI 전체 (지수)")
    core: Optional[float] = Field(default=None, description="근원 CPI (지수)")
    sticky_core_cpi_yoy: Optional[float] = Field(default=None, description="애틀랜타 연은 경직 근원 CPI 전년비 (%)")
    flexible_core_cpi_yoy: Optional[float] = Field(default=None, description="애틀랜타 연은 유연 근원 CPI 전년비 (%)")
    breakeven_5y: Optional[float] = Field(default=None, description="5년 기대인플레이션 (%)")
    breakeven_10y: Optional[float] = Field(default=None, description="10년 기대인플레이션 (%)")
