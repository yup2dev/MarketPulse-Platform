"""표준 모델 ETFGainers — 상승률 상위 ETF (1행 = 종목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class ETFGainersQueryParams(QueryParams):
    """상승률 상위 ETF"""

    limit: int = Field(default=50, ge=1, description="최대 종목 수")


class ETFGainersData(Data):
    symbol: str = Field(description="ETF 코드")
    name: Optional[str] = Field(default=None, description="ETF 이름")
    price: Optional[float] = Field(default=None, description="가격")
    change: Optional[float] = Field(default=None, description="전일 대비")
    change_percent: Optional[float] = Field(default=None, description="전일 대비 (%)")
    volume: Optional[float] = Field(default=None, description="거래량")
