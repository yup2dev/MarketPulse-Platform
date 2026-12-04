"""표준 모델 IndexConstituents — 지수에 편입된 종목."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class IndexConstituentsQueryParams(QueryParams):
    """지수 편입 종목"""

    symbol: str = Field(description="지수 이름 (provider 가 받는 이름 — 예: sp500)")


class IndexConstituentsData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    sector: Optional[str] = Field(default=None, description="섹터")
