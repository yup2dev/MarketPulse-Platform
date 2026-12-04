"""표준 모델 HistoricalDividends — 배당 이력 (1행 = 배당락일 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class HistoricalDividendsQueryParams(QueryParams):
    """배당 이력"""

    symbol: str = Field(description="종목 코드")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class HistoricalDividendsData(Data):
    date: date_type = Field(description="배당락일")
    amount: float = Field(description="주당 배당금")
