"""뉴욕 연준 시계열 — 자금시장 금리(SOFR · EFFR · 목표 범위) · 보유 채권(SOMA) · 역레포. 표준 모델 Series 의 nyfed 구현.

공식 문서: https://markets.newyorkfed.org/static/docs/markets-api.html
  요청: GET /api/rates/secured/sofr/search.json?startDate=…&endDate=… · /api/soma/summary.json · /api/rp/reverserepo/propositions/search.json
  응답: {refRates: [{effectiveDate, percentRate, targetRateTo, …}]} · {soma: {summary: [{asOfDate, total}]}} · {repo: {operations: […]}}
받아 오기: 같은 응답을 나눠 쓰는 계열(SOFR · SOFR99 …)은 한 번만 부르고, 날짜순으로 편다
"""
import asyncio
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import in_range, split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.nyfed.utils.helpers import SERIES, daily_values, request

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 1


class NyfedSeriesQueryParams(SeriesQueryParams):
    """NYFED Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — SOFR · SOFR99 · EFFR · TARGET_UPPER · TARGET_LOWER · SOMA · RRP")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class NyfedSeriesData(SeriesData):
    """NYFED Series Data."""


class NyfedSeriesFetcher(ApiFetcher[NyfedSeriesQueryParams, list[NyfedSeriesData]]):
    """NYFED Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> NyfedSeriesQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=365 * DEFAULT_YEARS)
        return NyfedSeriesQueryParams(**values)

    @staticmethod
    async def aextract_data(query: NyfedSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbols, end = query.symbol.split(","), query.end_date or date.today()
        kinds = list(dict.fromkeys(SERIES[s][2] for s in symbols))
        calls = [request(k, query.start_date, end) for k in kinds]
        responses = dict(zip(kinds, await asyncio.gather(*(http.amake_json_request(url, params=params, timeout=60) for url, params in calls))))
        out: list[dict[str, Any]] = []
        for s in symbols:
            name, unit, kind, field = SERIES[s]
            values = daily_values(kind, field, responses[kind])
            out += [{"date": d, "symbol": s, "name": name, "value": values[d], "unit": unit}
                    for d in sorted(values) if in_range(d, query.start_date, end)]
        return out

    @staticmethod
    def transform_data(query: NyfedSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[NyfedSeriesData]:
        return [NyfedSeriesData.model_validate(d) for d in data]
