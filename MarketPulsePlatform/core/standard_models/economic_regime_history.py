"""표준 모델 EconomicRegimeHistory — 경기 국면 이력 — GDP 성장률 · CPI 전년비 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EconomicRegimeHistoryQueryParams(QueryParams):
    """경기 국면 이력 — GDP 성장률 · CPI 전년비"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class EconomicRegimeHistoryData(Data):
    date: date_type = Field(description="관측일")
    gdp_growth: Optional[float] = Field(default=None, description="실질 GDP 성장률 (분기, 연율 %)")
    cpi_yoy: Optional[float] = Field(default=None, description="CPI 전년비 (%)")
