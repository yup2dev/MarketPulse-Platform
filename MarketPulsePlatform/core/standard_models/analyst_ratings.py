"""표준 모델 AnalystRatings — 애널리스트 등급 변경 (1행 = 변경 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class AnalystRatingsQueryParams(QueryParams):
    """애널리스트 등급 변경"""

    symbol: str = Field(description="종목 코드")
    limit: int = Field(default=50, ge=1, description="최대 행 수 (최근부터)")


class AnalystRatingsData(Data):
    symbol: str = Field(description="종목 코드")
    date: date_type = Field(description="발표일")
    firm: Optional[str] = Field(default=None, description="증권사")
    action: Optional[str] = Field(default=None, description="변경 (upgrade · downgrade · maintain · initiate …)")
    from_grade: Optional[str] = Field(default=None, description="이전 등급")
    to_grade: Optional[str] = Field(default=None, description="새 등급")
