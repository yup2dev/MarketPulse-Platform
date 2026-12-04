"""표준 모델 EquityScreener — 조건에 맞는 종목 고르기.

표준은 분류 조건만 둔다. 지표 범위(PER · ROE …)는 그 지표를 가진 provider 가 더한다.
"""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityScreenerQueryParams(QueryParams):
    """종목 스크리너"""

    sector: Optional[str] = Field(default=None, description="섹터 (쉼표로 여러 개, 대소문자 무시)")
    industry: Optional[str] = Field(default=None, description="산업")
    exchange: Optional[str] = Field(default=None, description="거래소")
    limit: Optional[int] = Field(default=None, ge=1, description="최대 종목 수")


class EquityScreenerData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    sector: Optional[str] = Field(default=None, description="섹터")
    industry: Optional[str] = Field(default=None, description="산업")
    exchange: Optional[str] = Field(default=None, description="거래소")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
