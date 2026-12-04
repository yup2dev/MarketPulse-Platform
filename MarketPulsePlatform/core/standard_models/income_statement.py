"""표준 모델 IncomeStatement — 손익계산서 (1행 = 기간 하나의 계정 하나, 세로형)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class IncomeStatementQueryParams(QueryParams):
    """손익계산서"""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}}

    symbol: str = Field(description="종목 코드")
    period: str = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    limit: int = Field(default=5, ge=1, description="최대 기간 수")


class IncomeStatementData(Data):
    symbol: str = Field(description="종목 코드")
    period_ending: date_type = Field(description="회계 기간 끝")
    line_item: str = Field(description="계정 이름 (provider 표기 그대로)")
    value: Optional[float] = Field(default=None, description="값")
