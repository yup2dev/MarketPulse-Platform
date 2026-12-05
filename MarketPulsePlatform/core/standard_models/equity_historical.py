"""표준 모델 EquityHistorical — 종목의 봉(시가 · 고가 · 저가 · 종가 · 거래량) 이력."""
from datetime import date as date_type, datetime
from typing import Literal, Optional, Union

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityHistoricalQueryParams(QueryParams):
    """종목 가격 이력"""

    symbol: str = Field(description="종목 코드 (예: AAPL, 005930.KS)")
    start_date: Optional[date_type] = Field(default=None, description="시작일 (YYYY-MM-DD)")
    end_date: Optional[date_type] = Field(default=None, description="종료일 (YYYY-MM-DD, 그날 포함)")
    interval: Literal["1d", "1wk", "1mo"] = Field(default="1d", description="봉 간격 — 일 · 주 · 월")


class EquityHistoricalData(Data):
    date: Union[date_type, datetime] = Field(description="봉 날짜 (분봉은 시각까지)")
    open: Optional[float] = Field(default=None, description="시가")
    high: Optional[float] = Field(default=None, description="고가")
    low: Optional[float] = Field(default=None, description="저가")
    close: Optional[float] = Field(default=None, description="종가")
    volume: Optional[int] = Field(default=None, description="거래량")
