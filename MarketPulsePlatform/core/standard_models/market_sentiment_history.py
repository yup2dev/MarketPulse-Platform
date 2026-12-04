"""표준 모델 MarketSentimentHistory — 시장 심리 이력 — VIX · 하이일드 스프레드 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class MarketSentimentHistoryQueryParams(QueryParams):
    """시장 심리 이력 — VIX · 하이일드 스프레드"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class MarketSentimentHistoryData(Data):
    date: date_type = Field(description="관측일")
    vix: Optional[float] = Field(default=None, description="VIX")
    hy_spread: Optional[float] = Field(default=None, description="하이일드 스프레드 (%p)")
