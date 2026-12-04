"""표준 모델 MarketSentiment — 시장 심리 — VIX · 하이일드 스프레드 · 10년 금리 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class MarketSentimentQueryParams(QueryParams):
    """시장 심리 — VIX · 하이일드 스프레드 · 10년 금리"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class MarketSentimentData(Data):
    date: date_type = Field(description="관측일")
    vix: Optional[float] = Field(default=None, description="VIX")
    hy_spread: Optional[float] = Field(default=None, description="하이일드 스프레드 (%p)")
    treasury_10y: Optional[float] = Field(default=None, description="10년 국채 금리 (%)")
