"""표준 모델 EquityInfo — 회사 개요 (업종 · 소재지 · 규모)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class EquityInfoQueryParams(QueryParams):
    """회사 개요"""

    symbol: str = Field(description="종목 코드 (쉼표로 여러 개)")


class EquityInfoData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="회사명")
    sector: Optional[str] = Field(default=None, description="섹터")
    industry: Optional[str] = Field(default=None, description="산업")
    description: Optional[str] = Field(default=None, description="사업 설명")
    website: Optional[str] = Field(default=None, description="홈페이지")
    ceo: Optional[str] = Field(default=None, description="대표")
    employees: Optional[int] = Field(default=None, description="임직원 수")
    country: Optional[str] = Field(default=None, description="국가")
    exchange: Optional[str] = Field(default=None, description="상장 거래소")
