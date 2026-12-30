"""표준 모델 TreasuryAuctions — 국채 입찰 결과 (1행 = 입찰 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class TreasuryAuctionsQueryParams(QueryParams):
    """국채 입찰 결과"""


class TreasuryAuctionsData(Data):
    date: date_type = Field(description="입찰일")
    term: str = Field(description="만기 (2Y · 10Y …)")
    offering: Optional[float] = Field(default=None, description="발행 예정액")
    high_yield: Optional[float] = Field(default=None, description="낙찰 금리 (%)")
    bid_to_cover: Optional[float] = Field(default=None, description="응찰률 (응찰액 ÷ 낙찰액)")
