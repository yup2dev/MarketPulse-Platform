"""표준 모델 InstitutionsSummary — 전 기관 13F 요약을 한 번에 (보유 종목 없음)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import QueryParams
from MarketPulsePlatform.core.standard_models.institution_holdings import InstitutionalHoldingsData


class InstitutionsSummaryQueryParams(QueryParams):
    """전 기관 13F 요약"""

    period: Optional[str] = Field(default=None, description="보고 분기말 (YYYY-MM-DD, SEC reportDate). 비우면 최신 분기")


class InstitutionsSummaryData(InstitutionalHoldingsData):
    """기관 하나의 요약 — InstitutionalHoldings 와 같은 칸 (holdings 는 비어 있다)."""
