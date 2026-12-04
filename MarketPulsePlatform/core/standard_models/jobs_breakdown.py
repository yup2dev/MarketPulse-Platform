"""표준 모델 JobsBreakdown — 고용 구성 — 민간 · 정부 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class JobsBreakdownQueryParams(QueryParams):
    """고용 구성 — 민간 · 정부"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class JobsBreakdownData(Data):
    date: date_type = Field(description="관측일")
    private_payrolls: Optional[float] = Field(default=None, description="민간 고용 (천 명)")
    government_payrolls: Optional[float] = Field(default=None, description="정부 고용 (천 명)")
