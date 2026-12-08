"""표준 모델 SectorPerformance — 섹터별 종목 수 · 시가총액 합 · 대표 종목."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class SectorPerformanceQueryParams(QueryParams):
    """섹터 요약"""

    top: int = Field(default=50, ge=1, le=500, description="섹터마다 시가총액 상위 몇 종목까지")


class SectorStock(Data):
    """섹터 안의 종목 한 줄."""

    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    sector: Optional[str] = Field(default=None, description="섹터")
    industry: Optional[str] = Field(default=None, description="산업")
    market_cap: float = Field(default=0, description="시가총액")
    price: Optional[float] = Field(default=None, description="가격")
    change_pct: Optional[float] = Field(default=None, description="마지막 거래일 등락률 (%) — 히트맵 색")


class SectorPerformanceData(Data):
    sector: str = Field(description="섹터")
    count: int = Field(description="종목 수")
    total_market_cap: float = Field(description="시가총액 합")
    stocks: list[SectorStock] = Field(default_factory=list, description="시가총액 상위 종목")
