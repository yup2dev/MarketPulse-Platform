"""표준 모델 SeriesSearch — 통계 계열(또는 계열 묶음) 검색 (1행 = 결과 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class SeriesSearchQueryParams(QueryParams):
    """통계 계열 검색"""

    query: Optional[str] = Field(default=None, description="검색어 (이름 일부, 비우면 전부)")


class SeriesSearchData(Data):
    symbol: str = Field(description="계열 코드 (provider 표기 — 계열 ID 또는 계열 묶음 접두어)")
    name: str = Field(description="이름")
