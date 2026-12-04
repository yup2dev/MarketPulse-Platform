"""표준 모델 CompanyNews — 종목 뉴스 (1행 = 기사 하나)."""
from datetime import date as date_type, datetime
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class CompanyNewsQueryParams(QueryParams):
    """종목 뉴스"""

    symbol: Optional[str] = Field(default=None, description="종목 코드 (쉼표로 여러 개, 비우면 전체 시장)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")
    limit: int = Field(default=50, ge=1, le=1000, description="최대 기사 수")


class CompanyNewsData(Data):
    date: datetime = Field(description="게시 시각 (UTC)")
    title: str = Field(description="제목")
    url: Optional[str] = Field(default=None, description="기사 링크")
    source: Optional[str] = Field(default=None, description="매체")
    symbols: Optional[str] = Field(default=None, description="관련 종목 (쉼표로)")
    text: Optional[str] = Field(default=None, description="요약 · 본문 앞부분")
