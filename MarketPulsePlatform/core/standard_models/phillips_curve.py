"""표준 모델 PhillipsCurve — 필립스 곡선 — 실업률 · CPI 전년비 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class PhillipsCurveQueryParams(QueryParams):
    """필립스 곡선 — 실업률 · CPI 전년비"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class PhillipsCurveData(Data):
    date: date_type = Field(description="관측일")
    unemployment_rate: Optional[float] = Field(default=None, description="실업률 U-3 (%)")
    cpi_yoy: Optional[float] = Field(default=None, description="CPI 전년비 (%)")
