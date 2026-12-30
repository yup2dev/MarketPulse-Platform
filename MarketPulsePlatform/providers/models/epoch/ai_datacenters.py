"""Epoch AI 데이터센터 — 시설마다 언제 얼마의 전력에 이르렀나 (앞날은 Epoch 의 예상). 표준 모델 AiDatacenters 의 epoch 구현.

원문: https://epoch.ai/data/data-centers
  요청: GET data_centers.csv (시설 · 소유 회사 · 나라) · data_center_timelines.csv (시설 × 날짜)
받아 오기: 두 파일을 시설 이름으로 잇는다. 대형 시설 위주 표본이라 전 세계 합계가 아니다
"""
import asyncio
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.ai_datacenters import AiDatacentersData, AiDatacentersQueryParams
from MarketPulsePlatform.providers.models.epoch.utils.helpers import SITES_URL, TIMELINES_URL, datacenter_rows


class EpochAiDatacentersQueryParams(AiDatacentersQueryParams):
    """EPOCH AiDatacenters Query."""


class EpochAiDatacentersData(AiDatacentersData):
    """EPOCH AiDatacenters Data."""

    country: Optional[str] = Field(default=None, description="나라")


class EpochAiDatacentersFetcher(ApiFetcher[EpochAiDatacentersQueryParams, list[EpochAiDatacentersData]]):
    """EPOCH AiDatacenters Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> EpochAiDatacentersQueryParams:
        return EpochAiDatacentersQueryParams(**params)

    @staticmethod
    async def aextract_data(query: EpochAiDatacentersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return datacenter_rows(*await asyncio.gather(http.amake_text_request(SITES_URL), http.amake_text_request(TIMELINES_URL)))

    @staticmethod
    def transform_data(query: EpochAiDatacentersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[EpochAiDatacentersData]:
        return [EpochAiDatacentersData.model_validate(d) for d in data]
