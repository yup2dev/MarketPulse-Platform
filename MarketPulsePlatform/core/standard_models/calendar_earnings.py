"""표준 모델 CalendarEarnings — 실적 발표 일정 (1행 = 종목 하나의 발표)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CalendarEarningsQueryParams(QueryParams):
    """실적 발표 일정"""

    start_date: Optional[date_type] = Field(default=None, description="시작일 (비우면 오늘)")
    end_date: Optional[date_type] = Field(default=None, description="종료일 (비우면 시작일)")


class CalendarEarningsData(Data):
    report_date: date_type = Field(description="발표일")
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="회사 이름")
    eps_consensus: Optional[float] = Field(default=None, description="EPS 예상치")
    reporting_time: Optional[str] = Field(default=None, description="발표 시점 (bmo 장 전 · amc 장 후 · None 미정)")
