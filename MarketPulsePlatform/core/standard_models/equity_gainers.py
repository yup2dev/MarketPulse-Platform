"""표준 모델 EquityGainers — 상승률 상위 종목 (1행 = 종목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityGainersQueryParams(QueryParams):
    """상승률 상위 종목"""

    limit: int = Field(default=50, ge=1, description="최대 종목 수")


class EquityGainersData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    price: Optional[float] = Field(default=None, description="가격")
    change: Optional[float] = Field(default=None, description="전일 대비")
    change_percent: Optional[float] = Field(default=None, description="전일 대비 (%)")
    volume: Optional[float] = Field(default=None, description="거래량")
