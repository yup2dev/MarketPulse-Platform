"""표준 모델 KeyEconomicIndicators — 주요 경제 지표 개요 — 최근 2개 관측 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class KeyEconomicIndicatorsQueryParams(QueryParams):
    """주요 경제 지표 개요 — 최근 2개 관측"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class KeyEconomicIndicatorsData(Data):
    date: date_type = Field(description="관측일")
    gdp: Optional[float] = Field(default=None, description="실질 GDP 성장률 (분기, 연율 %)")
    unemployment: Optional[float] = Field(default=None, description="실업률 (%)")
    cpi: Optional[float] = Field(default=None, description="소비자물가지수 (지수)")
    fed_funds_rate: Optional[float] = Field(default=None, description="연방기금 실효금리 (%)")
    retail_sales: Optional[float] = Field(default=None, description="소매판매 (백만 달러)")
    consumer_sentiment: Optional[float] = Field(default=None, description="미시간대 소비자심리 (지수)")
