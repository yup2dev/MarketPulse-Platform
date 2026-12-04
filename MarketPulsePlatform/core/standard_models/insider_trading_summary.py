"""표준 모델 InsiderTradingSummary — 내부자 거래 요약 — 최근 기간 매수 · 매도 합계 (1행 = 항목 하나)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InsiderTradingSummaryQueryParams(QueryParams):
    """내부자 거래 요약 — 최근 기간 매수 · 매도 합계"""

    symbol: str = Field(description="종목 코드")


class InsiderTradingSummaryData(Data):
    symbol: str = Field(description="종목 코드")
    category: str = Field(description="항목 (provider 표기 — 예: Purchases · Sales · Net Shares Purchased)")
    shares: Optional[float] = Field(default=None, description="주식 수 (비율 항목이면 비율)")
    transactions: Optional[int] = Field(default=None, description="거래 건수")
