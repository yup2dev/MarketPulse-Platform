"""표준 모델 GdpReal — GDP — 실질 성장률 · 수준 (분기) (1행 = 관측 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class GdpRealQueryParams(QueryParams):
    """GDP — 실질 성장률 · 수준 (분기)"""

    country: Optional[str] = Field(default=None, description="국가 (provider 가 지원하는 표기 — 예: US · united_states)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class GdpRealData(Data):
    date: date_type = Field(description="관측일 (월 · 분기 통계는 기간 첫날)")
    country: Optional[str] = Field(default=None, description="국가")
    value: float = Field(description="값 (성장률이면 %, 수준이면 십억 달러)")
