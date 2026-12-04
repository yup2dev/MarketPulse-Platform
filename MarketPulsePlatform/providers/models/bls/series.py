"""BLS 계열 시계열 — 표준 모델 Series 의 bls 구현 (symbol = BLS 계열 ID, 예: CUUR0000SA0 CPI · LNS14000000 실업률).

받아 오기: 연도 구간(키 있으면 20년, 없으면 10년)마다 요청 → 계열 · 날짜 행으로 펴고 날짜순 정렬, 연평균 코드는 뺀다.
공식 문서: https://www.bls.gov/developers/api_signature_v2.htm — 키(선택): bls_api_key (환경 변수 BLS_API_KEY)
"""
import asyncio
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.bls.utils.helpers import V1_URL, V2_URL, check, series_ids, series_rows, year_chunks


class BlsSeriesQueryParams(SeriesQueryParams):
    """BLS Series Query."""


class BlsSeriesData(SeriesData):
    """BLS Series Data — symbol = BLS 계열 ID."""

    period: Optional[str] = Field(default=None, description="BLS 기간 코드 (M01 · Q01 · A01 …)")
    preliminary: Optional[bool] = Field(default=None, description="잠정치 여부")


class BlsSeriesFetcher(ApiFetcher[BlsSeriesQueryParams, list[BlsSeriesData]]):
    """BLS Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> BlsSeriesQueryParams:
        return BlsSeriesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: BlsSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = (credentials or {}).get("bls_api_key")
        ids = series_ids(query.symbol)

        async def one(first: int, last: int) -> dict[str, Any]:
            payload: dict[str, Any] = {"seriesid": ids, "startyear": str(first), "endyear": str(last)}
            if key:
                payload.update(registrationkey=key, catalog=True)
            return check(await http.amake_json_request(V2_URL if key else V1_URL, method="POST", json_body=payload, timeout=30))

        bodies = await asyncio.gather(*(one(a, b) for a, b in year_chunks(query.start_date, query.end_date, bool(key))))
        rows = [r for body in bodies for r in series_rows(body, query.start_date, query.end_date)]
        return sorted(rows, key=lambda r: (r["symbol"], r["date"]))

    @staticmethod
    def transform_data(query: BlsSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[BlsSeriesData]:
        return [BlsSeriesData.model_validate(d) for d in data]
