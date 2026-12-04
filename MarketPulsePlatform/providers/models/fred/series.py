"""FRED 계열 조회 — FRED 공식 API 문서 기준.

관측치  https://fred.stlouisfed.org/docs/api/fred/series_observations.html
  요청: series_id · observation_start · observation_end · units · frequency · aggregation_method · limit · api_key · file_type=json
  응답: {"observations": [{"date": "YYYY-MM-DD", "value": "1.23" | ".", "realtime_start", "realtime_end"}, …]}  ("." = 값 없음)
계열 정보 https://fred.stlouisfed.org/docs/api/fred/series.html
  응답: {"seriess": [{"title", "units", "frequency", "seasonal_adjustment", "notes", …}]}

받아 오기: 계열마다 관측치 · 계열 정보를 받아 세로형 행으로 → {"rows": [{"date", "symbol", "value", "name", "unit"}, …],
          "metadata": {계열 ID: 계열 정보}}. 값 없는 날('.')은 행을 만들지 않고 경고로.
다듬기:   rows 를 FredSeriesData 로 검증, metadata 는 그대로 (MetaResult).
"""
import asyncio
from typing import Any, Literal, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.core.common import MpError, require_key
from MarketPulsePlatform.providers.models.fred.utils.helpers import (
    AGGREGATIONS, FREQUENCIES, OBSERVATIONS_URL, SERIES_INFO_TIMEOUT, SERIES_URL, TRANSFORMS,
    info_params, observation_params, series_block, series_ids, to_rows,
)
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams


class FredSeriesQueryParams(SeriesQueryParams):
    """FRED Series Query."""

    __alias_dict__ = {
        "symbol": "series_id",
        "start_date": "observation_start",
        "end_date": "observation_end",
        "transform": "units",
    }
    __json_schema_extra__ = {
        "frequency": {"choices": FREQUENCIES},
        "aggregation_method": {"choices": AGGREGATIONS},
        "transform": {"choices": TRANSFORMS},
    }

    frequency: Optional[Literal[
        "a", "q", "m", "w", "d", "wef", "weth", "wew", "wetu", "wem", "wesu", "wesa", "bwew", "bwem",
    ]] = Field(
        default=None,
        description="빈도를 낮춰 묶기 (비우면 원래 빈도) — a 연 · q 분기 · m 월 · w 주 · d 일 · "
                    "wef/weth/wew/wetu/wem/wesu/wesa 금/목/수/화/월/일/토요일에 끝나는 주 · bwew/bwem 수/월요일에 끝나는 2주",
    )
    aggregation_method: Optional[Literal["avg", "sum", "eop"]] = Field(
        default="eop", description="frequency 로 묶을 때 — avg 평균 · sum 합 · eop 기간 마지막 값 (frequency 가 없으면 쓰지 않는다)",
    )
    transform: Optional[Literal["chg", "ch1", "pch", "pc1", "pca", "cch", "cca", "log"]] = Field(
        default=None,
        description="값 변환 (비우면 원값) — chg 변화 · ch1 1년 전 대비 변화 · pch 변화율 · pc1 1년 전 대비 변화율 · "
                    "pca 연율 복리 변화율 · cch 연속복리 변화율 · cca 연율 연속복리 변화율 · log 자연로그",
    )
    limit: int = Field(default=100000, ge=1, le=100000, description="계열마다 최대 관측치 수")


class FredSeriesData(SeriesData):
    """FRED Series Data — symbol = 계열 ID, name = 계열 제목."""


class FredSeriesFetcher(ApiFetcher[FredSeriesQueryParams, list[FredSeriesData]]):
    """FRED Series Fetcher — 동기(extract_data) · 비동기(aextract_data) 둘 다."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredSeriesQueryParams:
        return FredSeriesQueryParams(**params)

    @staticmethod
    def extract_data(query: FredSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        api_key = require_key(credentials, "fred")
        out = []
        for sid in series_ids(query):
            observations = http.make_json_request(OBSERVATIONS_URL, params=observation_params(query, sid, api_key))
            try:
                info = http.make_json_request(SERIES_URL, params=info_params(sid, api_key), timeout=SERIES_INFO_TIMEOUT)
            except (MpError, OSError):
                info = None
            out.append(series_block(query, sid, observations, info))
        return to_rows(out)

    @staticmethod
    async def aextract_data(query: FredSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        api_key = require_key(credentials, "fred")

        async def one(sid: str) -> dict[str, Any]:
            observations = await http.amake_json_request(OBSERVATIONS_URL, params=observation_params(query, sid, api_key))
            try:
                info = await http.amake_json_request(SERIES_URL, params=info_params(sid, api_key), timeout=SERIES_INFO_TIMEOUT)
            except (MpError, OSError, asyncio.TimeoutError):
                info = None
            return series_block(query, sid, observations, info)

        return to_rows(list(await asyncio.gather(*(one(sid) for sid in series_ids(query)))))

    @staticmethod
    def transform_data(query: FredSeriesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredSeriesData]]:
        return MetaResult(result=[FredSeriesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])