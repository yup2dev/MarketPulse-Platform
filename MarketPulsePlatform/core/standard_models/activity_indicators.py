"""표준 모델 ActivityIndicators — 경기 활동 지표 — 시카고 연은 CFNAI · Sahm 규칙 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class ActivityIndicatorsQueryParams(QueryParams):
    """경기 활동 지표 — 시카고 연은 CFNAI · Sahm 규칙"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class ActivityIndicatorsData(Data):
    date: date_type = Field(description="관측일")
    cfnai: Optional[float] = Field(default=None, description="시카고 연은 국가활동지수 CFNAI")
    cfnai_ma3: Optional[float] = Field(default=None, description="CFNAI 3개월 이동평균")
    cfnai_diffusion: Optional[float] = Field(default=None, description="CFNAI 확산지수")
    sahm_rule: Optional[float] = Field(default=None, description="Sahm 규칙 경기침체 지표 (%p)")
