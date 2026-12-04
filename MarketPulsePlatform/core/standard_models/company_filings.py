"""표준 모델 CompanyFilings — 공시 목록 (1행 = 공시 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CompanyFilingsQueryParams(QueryParams):
    """공시 목록"""

    symbol: str = Field(description="종목 코드")
    form_type: Optional[str] = Field(default=None, description="공시 유형 (쉼표로 여러 개 — 예: 10-K,10-Q,8-K)")
    limit: int = Field(default=100, ge=1, description="최대 공시 수")


class CompanyFilingsData(Data):
    symbol: str = Field(description="종목 코드")
    filing_date: date_type = Field(description="공시일")
    form_type: str = Field(description="공시 유형")
    title: Optional[str] = Field(default=None, description="제목")
    url: Optional[str] = Field(default=None, description="공시 링크")
