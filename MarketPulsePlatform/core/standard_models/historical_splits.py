"""표준 모델 HistoricalSplits — 주식 분할 이력 (1행 = 분할 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class HistoricalSplitsQueryParams(QueryParams):
    """주식 분할 이력"""

    symbol: str = Field(description="종목 코드")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class HistoricalSplitsData(Data):
    date: date_type = Field(description="분할일")
    ratio: float = Field(description="분할 비율 (2:1 이면 2.0, 병합이면 1보다 작다)")
