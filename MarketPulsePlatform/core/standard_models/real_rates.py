"""표준 모델 RealRates — 실질 금리 — 명목 · TIPS 실질 · 기대인플레이션 (5 · 10년) (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class RealRatesQueryParams(QueryParams):
    """실질 금리 — 명목 · TIPS 실질 · 기대인플레이션 (5 · 10년)"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class RealRatesData(Data):
    date: date_type = Field(description="관측일")
    nominal_5y: Optional[float] = Field(default=None, description="명목 5년 국채 금리 (%)")
    nominal_10y: Optional[float] = Field(default=None, description="명목 10년 국채 금리 (%)")
    real_5y: Optional[float] = Field(default=None, description="TIPS 5년 실질금리 (%)")
    real_10y: Optional[float] = Field(default=None, description="TIPS 10년 실질금리 (%)")
    breakeven_5y: Optional[float] = Field(default=None, description="5년 기대인플레이션 (%)")
    breakeven_10y: Optional[float] = Field(default=None, description="10년 기대인플레이션 (%)")
