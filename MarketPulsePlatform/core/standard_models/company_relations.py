"""표준 모델 CompanyRelations — 종목 관계 (공급망 · 고객 · 경쟁 · 지분)."""
from typing import Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CompanyRelationsQueryParams(QueryParams):
    """종목 관계"""

    symbol: str = Field(description="종목 코드")

    @field_validator("symbol", mode="before")
    @classmethod
    def _upper(cls, v):
        return v.upper() if isinstance(v, str) else v


class CompanyRelationsData(Data):
    symbol: str = Field(description="관계 종목 코드")
    name: Optional[str] = Field(default=None, description="관계 종목명")
    relation_type: str = Field(description="관계 (supplier · customer · competitor …)")
    detail: Optional[str] = Field(default=None, description="설명")
    confidence: Optional[float] = Field(default=None, description="신뢰도 (0~1)")
    data_source: Optional[str] = Field(default=None, description="출처")
