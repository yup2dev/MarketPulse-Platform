"""표준 모델 CurrencyHistorical — 통화쌍 환율 이력 (1행 = 날짜 하나, 시가 · 고가 · 저가 · 종가)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CurrencyHistoricalQueryParams(QueryParams):
    """환율 이력"""

    base: str = Field(min_length=3, max_length=3, description="기준 통화 (예: EUR)")
    quote: str = Field(min_length=3, max_length=3, description="상대 통화 (예: USD)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")

    @field_validator("base", "quote", mode="before")
    @classmethod
    def _upper(cls, v):
        return v.upper() if isinstance(v, str) else v


class CurrencyHistoricalData(Data):
    date: date_type = Field(description="날짜")
    open: Optional[float] = Field(default=None, description="시가")
    high: Optional[float] = Field(default=None, description="고가")
    low: Optional[float] = Field(default=None, description="저가")
    close: Optional[float] = Field(default=None, description="종가 (base 1단위당 quote)")
