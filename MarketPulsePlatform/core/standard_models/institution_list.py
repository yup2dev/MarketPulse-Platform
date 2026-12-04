"""표준 모델 InstitutionsList — 13F 제출 기관 목록."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InstitutionsListQueryParams(QueryParams):
    """기관 목록"""

    limit: int = Field(default=100, ge=1, description="최대 기관 수")


class InstitutionInfo(Data):
    key: Optional[str] = Field(default=None, description="기관 식별자")
    name: Optional[str] = Field(default=None, description="기관명")
    manager: Optional[str] = Field(default=None, description="운용 책임자")
    cik: Optional[str] = Field(default=None, description="SEC CIK")
