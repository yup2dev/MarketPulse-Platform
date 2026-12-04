"""표준 모델 CompanyManagement — 경영진 (1행 = 임원 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CompanyManagementQueryParams(QueryParams):
    """경영진"""

    symbol: str = Field(description="종목 코드")


class CompanyManagementData(Data):
    symbol: str = Field(description="종목 코드")
    name: str = Field(description="이름")
    title: Optional[str] = Field(default=None, description="직위")
    age: Optional[int] = Field(default=None, description="나이")
    pay: Optional[float] = Field(default=None, description="보수 (연간)")
