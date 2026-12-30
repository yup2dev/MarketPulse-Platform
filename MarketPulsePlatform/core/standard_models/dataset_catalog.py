"""표준 모델 DatasetCatalog — 모아 둔 데이터셋의 출처 · 기준일 · 수집 상태 (1행 = 데이터셋 하나)."""
from datetime import date as date_type, datetime
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class DatasetCatalogQueryParams(QueryParams):
    """모아 둔 데이터셋 목록"""


class DatasetCatalogData(Data):
    dataset: str = Field(description="데이터셋 코드")
    title: str = Field(description="데이터셋 이름")
    source: str = Field(description="원출처")
    source_url: str = Field(description="원출처 주소")
    rows: int = Field(description="들어 있는 행 수")
    data_as_of: Optional[date_type] = Field(default=None, description="가장 최근 관측일")
    fetched_at: Optional[datetime] = Field(default=None, description="마지막으로 받은 시각 (UTC)")
    status: str = Field(description="마지막 수집 결과 (ok · failed)")
