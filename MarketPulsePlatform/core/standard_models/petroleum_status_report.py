"""표준 모델 PetroleumStatusReport — 미국 주간 석유 현황 (재고 · 생산 · 수입 · 정제 가동률) (1행 = 날짜 하나의 항목 하나, 세로형)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class PetroleumStatusReportQueryParams(QueryParams):
    """미국 주간 석유 현황 (재고 · 생산 · 수입 · 정제 가동률)"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class PetroleumStatusReportData(Data):
    date: date_type = Field(description="관측일 (주간 · 월간 통계는 기간 첫날 또는 끝날 — provider 표기)")
    category: str = Field(description="항목")
    value: Optional[float] = Field(default=None, description="값")
    unit: Optional[str] = Field(default=None, description="단위")
