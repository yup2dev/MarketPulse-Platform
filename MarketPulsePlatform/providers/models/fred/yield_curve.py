"""FRED 수익률 곡선 — 미 재무부 고정 만기(CMT) 국채 금리를 만기마다 기준일까지의 마지막 관측 하나씩.

시리즈: DGS1MO · DGS3MO · DGS6MO · DGS1 · DGS2 · DGS3 · DGS5 · DGS7 · DGS10 · DGS20 · DGS30 (utils/helpers.YIELD_CURVE)
요청: series/observations?series_id=…&sort_order=desc&limit=1&observation_end=<기준일>
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.yield_curve import YieldCurveData, YieldCurveQueryParams
from MarketPulsePlatform.providers.models.fred.utils.helpers import yield_curve_rows


class FredYieldCurveQueryParams(YieldCurveQueryParams):
    """FRED Yield Curve Query."""


class FredYieldCurveData(YieldCurveData):
    """FRED Yield Curve Data."""

    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")


class FredYieldCurveFetcher(ApiFetcher[FredYieldCurveQueryParams, list[FredYieldCurveData]]):
    """FRED Yield Curve Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredYieldCurveQueryParams:
        return FredYieldCurveQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredYieldCurveQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await yield_curve_rows(require_key(credentials, "fred"), query.date)

    @staticmethod
    def transform_data(query: FredYieldCurveQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredYieldCurveData]:
        return [FredYieldCurveData.model_validate(d) for d in data]
