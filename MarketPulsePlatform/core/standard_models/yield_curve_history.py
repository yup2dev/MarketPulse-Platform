"""표준 모델 YieldCurveHistory — 만기별 국채 금리 이력 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class YieldCurveHistoryQueryParams(QueryParams):
    """만기별 국채 금리 이력"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class YieldCurveHistoryData(Data):
    date: date_type = Field(description="관측일")
    rate_3m: Optional[float] = Field(default=None, description="3개월 국채 (%)")
    rate_6m: Optional[float] = Field(default=None, description="6개월 국채 (%)")
    rate_1y: Optional[float] = Field(default=None, description="1년 국채 (%)")
    rate_2y: Optional[float] = Field(default=None, description="2년 국채 (%)")
    rate_5y: Optional[float] = Field(default=None, description="5년 국채 (%)")
    rate_10y: Optional[float] = Field(default=None, description="10년 국채 (%)")
    rate_30y: Optional[float] = Field(default=None, description="30년 국채 (%)")
