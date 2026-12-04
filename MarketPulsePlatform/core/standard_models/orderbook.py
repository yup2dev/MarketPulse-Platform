"""표준 모델 Orderbook — 호가 (1행 = 가격 단계 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class OrderbookQueryParams(QueryParams):
    """호가"""

    symbol: str = Field(description="종목 코드")
    depth: int = Field(default=10, ge=1, le=50, description="쪽마다 단계 수")


class OrderbookData(Data):
    symbol: str = Field(description="종목 코드")
    side: str = Field(description="bid 매수 · ask 매도")
    level: int = Field(description="단계 (1 = 최우선)")
    price: float = Field(description="가격")
    size: Optional[float] = Field(default=None, description="수량")
