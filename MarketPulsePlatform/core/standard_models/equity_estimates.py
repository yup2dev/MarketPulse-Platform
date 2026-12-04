"""표준 모델 EquityEstimates — 애널리스트 실적 추정 (1행 = 기간 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityEstimatesQueryParams(QueryParams):
    """애널리스트 실적 추정"""

    symbol: str = Field(description="종목 코드")


class EquityEstimatesData(Data):
    symbol: str = Field(description="종목 코드")
    period: str = Field(description="기간 (provider 표기 — 예: 이번 분기 · 다음 해)")
    eps_avg: Optional[float] = Field(default=None, description="EPS 추정 평균")
    eps_low: Optional[float] = Field(default=None, description="EPS 추정 최저")
    eps_high: Optional[float] = Field(default=None, description="EPS 추정 최고")
    revenue_avg: Optional[float] = Field(default=None, description="매출 추정 평균")
    revenue_low: Optional[float] = Field(default=None, description="매출 추정 최저")
    revenue_high: Optional[float] = Field(default=None, description="매출 추정 최고")
    num_analysts: Optional[int] = Field(default=None, description="EPS 추정 애널리스트 수")
