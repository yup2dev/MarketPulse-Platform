"""표준 모델 LaborMarketIndicators — 노동시장 지표 묶음 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class LaborMarketIndicatorsQueryParams(QueryParams):
    """노동시장 지표 묶음"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class LaborMarketIndicatorsData(Data):
    date: date_type = Field(description="관측일")
    unemployment_rate: Optional[float] = Field(default=None, description="실업률 U-3 (%)")
    u6_rate: Optional[float] = Field(default=None, description="광의 실업률 U-6 (%)")
    participation_rate: Optional[float] = Field(default=None, description="경제활동참가율 (%)")
    nonfarm_payroll: Optional[float] = Field(default=None, description="비농업 고용 (천 명)")
    job_openings: Optional[float] = Field(default=None, description="구인 건수 JOLTS (천 건)")
    quits_rate: Optional[float] = Field(default=None, description="자발적 이직률 (%)")
    initial_claims: Optional[float] = Field(default=None, description="신규 실업수당 청구 (건)")
    continuing_claims: Optional[float] = Field(default=None, description="계속 실업수당 청구 (건)")
    hourly_earnings: Optional[float] = Field(default=None, description="평균 시간당 임금 (달러)")
    unit_labor_cost: Optional[float] = Field(default=None, description="단위노동비용 (지수)")
    productivity: Optional[float] = Field(default=None, description="노동생산성 (지수)")
