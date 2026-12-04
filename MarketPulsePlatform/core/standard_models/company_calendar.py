"""표준 모델 CompanyCalendar — 회사 일정 — 실적 발표 · 배당 (1행 = 일정 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CompanyCalendarQueryParams(QueryParams):
    """회사 일정 — 실적 발표 · 배당"""

    symbol: str = Field(description="종목 코드")


class CompanyCalendarData(Data):
    symbol: str = Field(description="종목 코드")
    event: str = Field(description="일정 (earnings · ex_dividend · dividend_payment)")
    date: date_type = Field(description="날짜")
