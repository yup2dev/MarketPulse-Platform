"""표준 모델 AnalystRecommendations — 애널리스트 투자의견 분포 (1행 = 시점 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class AnalystRecommendationsQueryParams(QueryParams):
    """애널리스트 투자의견 분포"""

    symbol: str = Field(description="종목 코드")
    limit: int = Field(default=12, ge=1, description="최대 행 수 (최근부터)")


class AnalystRecommendationsData(Data):
    symbol: str = Field(description="종목 코드")
    date: Optional[date_type] = Field(default=None, description="기준일 (현재 합의면 None)")
    strong_buy: Optional[int] = Field(default=None, description="적극 매수 의견 수")
    buy: Optional[int] = Field(default=None, description="매수 의견 수")
    hold: Optional[int] = Field(default=None, description="보유 의견 수")
    sell: Optional[int] = Field(default=None, description="매도 의견 수")
    strong_sell: Optional[int] = Field(default=None, description="적극 매도 의견 수")
