"""표준 모델 NonFarmPayrolls — 비농업 고용 (1행 = 관측 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class NonFarmPayrollsQueryParams(QueryParams):
    """비농업 고용"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class NonFarmPayrollsData(Data):
    date: date_type = Field(description="관측일 (월 · 분기 통계는 기간 첫날)")
    value: float = Field(description="고용 (천 명)")
