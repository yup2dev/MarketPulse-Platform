"""표준 모델 EconomicCalendar — 경제 지표 발표 일정 (1행 = 발표 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EconomicCalendarQueryParams(QueryParams):
    """경제 지표 발표 일정"""

    start_date: Optional[date_type] = Field(default=None, description="시작일 (비우면 오늘)")
    end_date: Optional[date_type] = Field(default=None, description="종료일 (비우면 시작일)")
    country: Optional[str] = Field(default=None, description="국가 (부분 일치, 대소문자 무시 — 예: United States)")


class EconomicCalendarData(Data):
    date: date_type = Field(description="발표일")
    time: Optional[str] = Field(default=None, description="발표 시각 (GMT, HH:MM)")
    country: Optional[str] = Field(default=None, description="국가")
    event: str = Field(description="지표 · 이벤트 이름")
    actual: Optional[str] = Field(default=None, description="발표 값 (발표 전이면 None)")
    consensus: Optional[str] = Field(default=None, description="예상 값")
    previous: Optional[str] = Field(default=None, description="직전 값")
    importance: Optional[str] = Field(default=None, description="시장 영향 (high · medium · low)")
