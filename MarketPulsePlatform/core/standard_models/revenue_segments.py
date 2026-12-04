"""표준 모델 RevenueSegments — 사업 · 지역별 매출 (1행 = 기간 하나의 부문 하나, 세로형)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class RevenueSegmentsQueryParams(QueryParams):
    """사업 · 지역별 매출"""

    __json_schema_extra__ = {"segment_type": {"choices": ["product", "geographic"]}, "period": {"choices": ["annual", "quarter"]}}

    symbol: str = Field(description="종목 코드")
    segment_type: str = Field(default="product", description="부문 종류 (product 사업 · geographic 지역)")
    period: str = Field(default="annual", description="주기 (annual · quarter)")


class RevenueSegmentsData(Data):
    symbol: str = Field(description="종목 코드")
    period_ending: date_type = Field(description="회계 기간 끝")
    segment_type: str = Field(description="부문 종류")
    segment: str = Field(description="부문 이름")
    revenue: Optional[float] = Field(default=None, description="매출")
