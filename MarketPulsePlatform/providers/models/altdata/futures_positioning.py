"""대안 데이터 선물 포지션 — CFTC 주간 보고의 투기 세력 순포지션. 표준 모델 FuturesPositioning 의 altdata 구현.

원출처: https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm (화요일 기준, 금요일 발표)
받아 오기: 금융 선물은 레버리지 펀드, 원자재는 머니매니저 — 최근 주와 3년 안에서의 자리를 계산한다
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ComputeFetcher
from MarketPulsePlatform.core.standard_models.futures_positioning import FuturesPositioningData, FuturesPositioningQueryParams
from MarketPulsePlatform.providers.models.altdata.utils.tables import positioning_rows


class AltdataFuturesPositioningQueryParams(FuturesPositioningQueryParams):
    """ALTDATA FuturesPositioning Query."""


class AltdataFuturesPositioningData(FuturesPositioningData):
    """ALTDATA FuturesPositioning Data."""

    group: str = Field(description="묶음 (주식 · 금리 · 통화 · 원자재)")
    net_pct_oi: Optional[float] = Field(default=None, description="순포지션 ÷ 미결제약정 (%)")
    percentile: Optional[float] = Field(default=None, description="최근 3년 안에서의 자리 (0 = 가장 약세, 100 = 가장 강세)")


class AltdataFuturesPositioningFetcher(ComputeFetcher[AltdataFuturesPositioningQueryParams, list[AltdataFuturesPositioningData]]):
    """ALTDATA FuturesPositioning Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AltdataFuturesPositioningQueryParams:
        return AltdataFuturesPositioningQueryParams(**params)

    @staticmethod
    def extract_data(query: AltdataFuturesPositioningQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return positioning_rows()

    @staticmethod
    def transform_data(query: AltdataFuturesPositioningQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AltdataFuturesPositioningData]:
        return [AltdataFuturesPositioningData.model_validate(d) for d in data]
