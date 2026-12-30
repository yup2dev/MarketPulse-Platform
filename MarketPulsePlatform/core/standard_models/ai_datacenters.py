"""표준 모델 AiDatacenters — AI 데이터센터의 전력 연표 (1행 = 시설 하나의 날짜 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class AiDatacentersQueryParams(QueryParams):
    """AI 데이터센터의 전력 연표"""


class AiDatacentersData(Data):
    date: date_type = Field(description="그 전력에 이른 날 (앞날이면 예상)")
    name: str = Field(description="시설 이름")
    owner: Optional[str] = Field(default=None, description="소유 회사 (모르면 비움)")
    power_mw: float = Field(description="시설 전체 전력 (MW)")
