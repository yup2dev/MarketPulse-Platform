"""표준 모델 YieldCurve — 기준일의 만기별 국채 금리 (1행 = 만기 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class YieldCurveQueryParams(QueryParams):
    """수익률 곡선"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 만기마다 이날까지의 마지막 관측 (비우면 최신)")


class YieldCurveData(Data):
    date: date_type = Field(description="관측일 (만기마다 다를 수 있다)")
    maturity: str = Field(description="만기 (1m · 3m · 1y · 10y …)")
    maturity_years: float = Field(description="만기 (년)")
    rate: float = Field(description="금리 (%)")
