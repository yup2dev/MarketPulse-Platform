"""표준 모델 CryptoHistorical — 암호화폐 가격 이력 (1행 = 날짜 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CryptoHistoricalQueryParams(QueryParams):
    """암호화폐 가격 이력"""

    symbol: str = Field(description="암호화폐 코드 (예: BTC)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class CryptoHistoricalData(Data):
    date: date_type = Field(description="날짜")
    open: Optional[float] = Field(default=None, description="시가")
    high: Optional[float] = Field(default=None, description="고가")
    low: Optional[float] = Field(default=None, description="저가")
    close: Optional[float] = Field(default=None, description="종가")
    volume: Optional[float] = Field(default=None, description="거래량")
