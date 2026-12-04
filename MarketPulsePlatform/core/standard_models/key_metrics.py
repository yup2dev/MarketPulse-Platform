"""표준 모델 KeyMetrics — 밸류에이션 · 수익성 핵심 지표 (1행 = 종목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class KeyMetricsQueryParams(QueryParams):
    """밸류에이션 · 수익성 핵심 지표"""

    symbol: str = Field(description="종목 코드 (쉼표로 여러 개)")


class KeyMetricsData(Data):
    symbol: str = Field(description="종목 코드")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    pe_ratio: Optional[float] = Field(default=None, description="PER (최근 12개월)")
    price_to_book: Optional[float] = Field(default=None, description="PBR")
    dividend_yield: Optional[float] = Field(default=None, description="배당수익률 (비율, 0.02 = 2%)")
    return_on_equity: Optional[float] = Field(default=None, description="ROE (비율)")
    debt_to_equity: Optional[float] = Field(default=None, description="부채비율 D/E")
    beta: Optional[float] = Field(default=None, description="베타")
