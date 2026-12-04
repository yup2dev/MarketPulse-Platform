"""표준 모델 InitialClaims — 실업수당 청구 — 신규 · 4주 평균 · 계속 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InitialClaimsQueryParams(QueryParams):
    """실업수당 청구 — 신규 · 4주 평균 · 계속"""

    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class InitialClaimsData(Data):
    date: date_type = Field(description="관측일")
    initial_claims: Optional[float] = Field(default=None, description="신규 실업수당 청구 (건)")
    initial_claims_ma4w: Optional[float] = Field(default=None, description="신규 청구 4주 이동평균 (건)")
    continuing_claims: Optional[float] = Field(default=None, description="계속 실업수당 청구 (건)")
