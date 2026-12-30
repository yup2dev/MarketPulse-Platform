"""표준 모델 FuturesPositioning — 선물 투기 세력의 순포지션 (1행 = 계약 하나의 가장 최근 주)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class FuturesPositioningQueryParams(QueryParams):
    """선물 투기 세력의 순포지션"""


class FuturesPositioningData(Data):
    symbol: str = Field(description="계약 코드")
    name: str = Field(description="계약 이름")
    date: date_type = Field(description="포지션 기준일")
    net: float = Field(description="순포지션 (매수 − 매도, 계약 수)")
    change: Optional[float] = Field(default=None, description="한 주 전보다 바뀐 계약 수")
