"""표준 모델 EquityPeers — 비슷한 종목 (1행 = 종목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityPeersQueryParams(QueryParams):
    """비슷한 종목"""

    symbol: str = Field(description="종목 코드")


class EquityPeersData(Data):
    symbol: str = Field(description="비슷한 종목 코드")
