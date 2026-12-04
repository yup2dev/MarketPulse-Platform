"""표준 모델 HousingStarts — 주택 착공 · 건축 허가 (1행 = 관측 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class HousingStartsQueryParams(QueryParams):
    """주택 착공 · 건축 허가"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class HousingStartsData(Data):
    date: date_type = Field(description="관측일 (월 · 분기 통계는 기간 첫날)")
    value: float = Field(description="연율 환산 (천 호)")
