"""표준 모델 EconomicRegime — 경기 국면 판단 재료 — 성장 · 생산 · 고용 · 물가 최근 8개 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EconomicRegimeQueryParams(QueryParams):
    """경기 국면 판단 재료 — 성장 · 생산 · 고용 · 물가 최근 8개"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class EconomicRegimeData(Data):
    date: date_type = Field(description="관측일")
    gdp_growth: Optional[float] = Field(default=None, description="실질 GDP 성장률 (분기, 연율 %)")
    industrial_production_yoy: Optional[float] = Field(default=None, description="산업생산 전년비 (%)")
    payrolls_yoy: Optional[float] = Field(default=None, description="비농업 고용 전년비 (%)")
    cpi_yoy: Optional[float] = Field(default=None, description="CPI 전년비 (%)")
