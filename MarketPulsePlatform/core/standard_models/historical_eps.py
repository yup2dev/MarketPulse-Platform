"""표준 모델 HistoricalEps — 기간별 실제 EPS (1행 = 회계 기간 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class HistoricalEpsQueryParams(QueryParams):
    """기간별 실제 EPS"""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}}

    symbol: str = Field(description="종목 코드")
    period: str = Field(default="quarter", description="주기 (annual 연간 · quarter 분기)")
    limit: int = Field(default=12, ge=1, description="최대 기간 수")


class HistoricalEpsData(Data):
    symbol: str = Field(description="종목 코드")
    period_ending: Optional[date_type] = Field(default=None, description="회계 기간 끝")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (Q1 · Q2 · Q3 · Q4 · FY)")
    fiscal_year: Optional[int] = Field(default=None, description="회계 연도")
    eps_actual: Optional[float] = Field(default=None, description="실제 EPS (기본)")
