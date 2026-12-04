"""표준 모델 TechnicalIndicators — 기술 지표 값 (1행 = 시점 하나)."""
from datetime import date as date_type, datetime
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class TechnicalIndicatorsQueryParams(QueryParams):
    """기술 지표 값"""

    __json_schema_extra__ = {"indicator": {"choices": ["sma", "ema", "rsi", "macd"]}, "timespan": {"choices": ["minute", "hour", "day", "week", "month"]}, "series_type": {"choices": ["open", "high", "low", "close"]}}

    symbol: str = Field(description="종목 코드")
    indicator: str = Field(default="sma", description="지표 (sma · ema · rsi · macd)")
    window: int = Field(default=20, ge=1, description="기간 (macd 는 쓰지 않는다)")
    timespan: str = Field(default="day", description="봉 단위 (minute · hour · day · week · month)")
    series_type: str = Field(default="close", description="계산할 가격 (open · high · low · close)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")
    limit: int = Field(default=250, ge=1, le=5000, description="최대 행 수")


class TechnicalIndicatorsData(Data):
    symbol: str = Field(description="종목 코드")
    date: datetime = Field(description="시점 (UTC)")
    indicator: str = Field(description="지표")
    value: Optional[float] = Field(default=None, description="지표 값 (macd 는 MACD 선)")
