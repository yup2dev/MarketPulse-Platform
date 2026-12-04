"""표준 모델 EquityHolders — 기관 · 펀드 보유자 (1행 = 보유자 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityHoldersQueryParams(QueryParams):
    """기관 · 펀드 보유자"""

    symbol: str = Field(description="종목 코드")


class EquityHoldersData(Data):
    symbol: str = Field(description="종목 코드")
    holder: str = Field(description="보유자")
    shares: Optional[float] = Field(default=None, description="보유 주식 수")
    value: Optional[float] = Field(default=None, description="보유 가치")
    percent_held: Optional[float] = Field(default=None, description="지분율 (비율)")
    date_reported: Optional[date_type] = Field(default=None, description="보고일")
