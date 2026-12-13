"""표준 모델 Financials — 재무제표 셋을 한 번에 (손익 · 재무상태 · 현금흐름 + 재무비율, 세로형)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class FinancialsQueryParams(QueryParams):
    """재무제표 셋을 한 번에"""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}}

    symbol: str = Field(description="종목 코드")
    period: str = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    limit: int = Field(default=5, ge=1, description="최대 기간 수")


class FinancialsData(Data):
    symbol: str = Field(description="종목 코드")
    statement: str = Field(description="재무제표 (income · balance · cash_flow · ratios — 비율은 % )")
    period_ending: date_type = Field(description="회계 기간 끝")
    line_item: str = Field(description="계정 이름 (provider 표기 그대로)")
    value: Optional[float] = Field(default=None, description="값")
