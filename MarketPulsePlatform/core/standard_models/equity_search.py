"""표준 모델 EquitySearch — 종목 검색 (1행 = 종목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquitySearchQueryParams(QueryParams):
    """종목 검색"""

    query: str = Field(description="검색어 (종목 코드 또는 회사 이름 일부)")
    limit: int = Field(default=20, ge=1, description="최대 결과 수")


class EquitySearchData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    exchange: Optional[str] = Field(default=None, description="거래소")
    currency: Optional[str] = Field(default=None, description="통화")
