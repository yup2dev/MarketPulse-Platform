"""표준 모델 StockSentiment — 종목에 대한 소셜 글 (1행 = 글 하나)."""
from datetime import datetime
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class StockSentimentQueryParams(QueryParams):
    """종목 소셜 감성"""

    symbol: str = Field(description="종목 코드 (예: AAPL)")
    limit: int = Field(default=30, ge=1, le=100, description="출처마다 최대 글 수")


class StockSentimentData(Data):
    symbol: str = Field(description="종목 코드")
    source: str = Field(description="출처 (stocktwits · reddit …)")
    created_at: Optional[datetime] = Field(default=None, description="작성 시각 (UTC)")
    text: str = Field(description="본문 또는 제목")
    sentiment: Optional[str] = Field(default=None, description="작성자가 단 감성 (bullish · bearish), 없으면 None")
    author: Optional[str] = Field(default=None, description="작성자")
    url: Optional[str] = Field(default=None, description="원문 링크")
