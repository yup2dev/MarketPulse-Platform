"""EIA 계열 시계열 — 표준 모델 Series 의 eia 구현 (symbol = EIA 계열 ID, 예: PET.WCESTUS1.W · STEO.BREPUUS.M).

받아 오기: 계열마다 /v2/seriesid/{ID} 요청(동시에) → 날짜순 행. 주간은 그 주 마지막 날, 월 · 분기 · 연은 기간 첫날.
공식 문서: https://www.eia.gov/opendata/documentation.php — 키: eia_api_key (환경 변수 EIA_API_KEY)
"""
import asyncio
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.eia.utils.helpers import SERIES_URL, check, observation_rows


class EiaSeriesQueryParams(SeriesQueryParams):
    """EIA Series Query."""


class EiaSeriesData(SeriesData):
    """EIA Series Data — symbol = EIA 계열 ID."""


class EiaSeriesFetcher(ApiFetcher[EiaSeriesQueryParams, list[EiaSeriesData]]):
    """EIA Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> EiaSeriesQueryParams:
        return EiaSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: EiaSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "eia")
        ids = [s.strip().upper() for s in query.symbol.split(",") if s.strip()]
        start = query.start_date.isoformat() if query.start_date else None
        end = query.end_date.isoformat() if query.end_date else None
        bodies = await asyncio.gather(*(http.amake_json_request(SERIES_URL.format(series_id=i), params={"api_key": key}, timeout=30)
                                        for i in ids))
        return [row for i, body in zip(ids, bodies) for row in observation_rows(i, check(body), start, end)]

    @staticmethod
    def transform_data(query: EiaSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[EiaSeriesData]:
        return [EiaSeriesData.model_validate(d) for d in data]
