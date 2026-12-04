"""표준 모델 EquityShortInterest — 공매도 잔고 (1행 = 결제일 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityShortInterestQueryParams(QueryParams):
    """공매도 잔고"""

    symbol: str = Field(description="종목 코드")
    limit: int = Field(default=24, ge=1, description="최대 행 수 (최근 결제일부터)")


class EquityShortInterestData(Data):
    symbol: str = Field(description="종목 코드")
    settlement_date: date_type = Field(description="결제일")
    short_interest: Optional[float] = Field(default=None, description="공매도 잔고 (주)")
    avg_daily_volume: Optional[float] = Field(default=None, description="평균 일 거래량")
    days_to_cover: Optional[float] = Field(default=None, description="숏 커버 일수")
