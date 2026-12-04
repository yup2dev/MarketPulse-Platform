"""표준 모델 GdpForecast — GDP 전망 (실질 성장률) (1행 = 나라 하나의 관측 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class GdpForecastQueryParams(QueryParams):
    """GDP 전망 (실질 성장률)"""

    country: Optional[str] = Field(default=None, description="국가 (쉼표로 여러 개, provider 표기 — 예: USA · KOR)")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class GdpForecastData(Data):
    date: date_type = Field(description="관측일 (기간 첫날)")
    country: Optional[str] = Field(default=None, description="국가")
    value: float = Field(description="실질 GDP 성장률 전망 (%)")
