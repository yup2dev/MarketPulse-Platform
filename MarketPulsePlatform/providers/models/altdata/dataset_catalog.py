"""대안 데이터 목록 — 무엇을 어디서 언제까지 모았는가. 표준 모델 DatasetCatalog 의 altdata 구현.

받아 오기: 수집기가 데이터셋마다 남긴 행(출처 · 기준일 · 상태)을 그대로 읽는다
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ComputeFetcher
from MarketPulsePlatform.core.standard_models.dataset_catalog import DatasetCatalogData, DatasetCatalogQueryParams
from MarketPulsePlatform.providers.models.altdata.utils.tables import catalog_rows


class AltdataDatasetCatalogQueryParams(DatasetCatalogQueryParams):
    """ALTDATA DatasetCatalog Query."""


class AltdataDatasetCatalogData(DatasetCatalogData):
    """ALTDATA DatasetCatalog Data."""

    frequency: Optional[str] = Field(default=None, description="발표 주기")
    topic: Optional[str] = Field(default=None, description="모은 이유 — 요즘 도는 이야기")
    topic_url: Optional[str] = Field(default=None, description="그 이야기의 게시물 · 기사")
    terms: Optional[str] = Field(default=None, description="이용 조건")
    message: Optional[str] = Field(default=None, description="실패했으면 이유")


class AltdataDatasetCatalogFetcher(ComputeFetcher[AltdataDatasetCatalogQueryParams, list[AltdataDatasetCatalogData]]):
    """ALTDATA DatasetCatalog Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AltdataDatasetCatalogQueryParams:
        return AltdataDatasetCatalogQueryParams(**params)

    @staticmethod
    def extract_data(query: AltdataDatasetCatalogQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return catalog_rows()

    @staticmethod
    def transform_data(query: AltdataDatasetCatalogQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AltdataDatasetCatalogData]:
        return [AltdataDatasetCatalogData.model_validate(d) for d in data]
