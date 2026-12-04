"""Nasdaq 경제 지표 발표 일정 — 날짜마다 api.nasdaq.com/api/calendar/economicevents 를 부른다 (키 없음).

받아 오기: 기간의 날마다 요청(동시에) → 이벤트 이름 · 값 정리, 국가로 거르기, 이름으로 시장 영향(high · medium · low)을 붙인다.
"""
import asyncio
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.economic_calendar import EconomicCalendarData, EconomicCalendarQueryParams
from MarketPulsePlatform.providers.models.nasdaq.utils.helpers import ECONOMIC_URL, HEADERS, days, economic_rows, response_rows


class NasdaqEconomicCalendarQueryParams(EconomicCalendarQueryParams):
    """Nasdaq Economic Calendar Query."""


class NasdaqEconomicCalendarData(EconomicCalendarData):
    """Nasdaq Economic Calendar Data."""


class NasdaqEconomicCalendarFetcher(ApiFetcher[NasdaqEconomicCalendarQueryParams, list[NasdaqEconomicCalendarData]]):
    """Nasdaq Economic Calendar Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> NasdaqEconomicCalendarQueryParams:
        query = NasdaqEconomicCalendarQueryParams(**params)
        days(query.start_date, query.end_date)   # 기간 검사 (거꾸로 · 너무 김 → 422)
        return query

    @staticmethod
    async def aextract_data(query: NasdaqEconomicCalendarQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        dates = days(query.start_date, query.end_date)
        bodies = await asyncio.gather(*(http.amake_json_request(ECONOMIC_URL, params={"date": d.isoformat()}, headers=HEADERS)
                                        for d in dates))
        return [row for d, body in zip(dates, bodies) for row in economic_rows(d, response_rows(body), query.country)]

    @staticmethod
    def transform_data(query: NasdaqEconomicCalendarQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[NasdaqEconomicCalendarData]:
        return [NasdaqEconomicCalendarData.model_validate(d) for d in data]
