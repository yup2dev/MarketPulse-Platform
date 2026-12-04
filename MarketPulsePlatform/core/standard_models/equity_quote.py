"""표준 모델 EquityQuote — 종목의 마지막 가격 한 줄."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityQuoteQueryParams(QueryParams):
    """종목 시세"""

    symbol: str = Field(description="종목 코드 (쉼표로 여러 개)")


class EquityQuoteData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    last_price: Optional[float] = Field(default=None, description="마지막 가격")
    change_percent: Optional[float] = Field(default=None, description="전일 대비 (%)")
    volume: Optional[int] = Field(default=None, description="거래량")
