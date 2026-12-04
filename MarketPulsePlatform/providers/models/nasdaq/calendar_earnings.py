"""Nasdaq 실적 발표 일정 — 날짜마다 api.nasdaq.com/api/calendar/earnings 를 부른다 (키 없음).

받아 오기: 기간의 날마다 요청(동시에) → '$1.23' · '($0.12)' 같은 글자 값을 숫자로, 발표 시점(time-pre-market → bmo)을 줄인다.
"""
import asyncio
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.calendar_earnings import CalendarEarningsData, CalendarEarningsQueryParams
from MarketPulsePlatform.providers.models.nasdaq.utils.helpers import EARNINGS_URL, HEADERS, days, earnings_rows, response_rows


class NasdaqCalendarEarningsQueryParams(CalendarEarningsQueryParams):
    """Nasdaq Earnings Calendar Query."""


class NasdaqCalendarEarningsData(CalendarEarningsData):
    """Nasdaq Earnings Calendar Data."""

    num_estimates: Optional[int] = Field(default=None, description="EPS 예상치를 낸 애널리스트 수")
    market_cap: Optional[float] = Field(default=None, description="시가총액 (달러)")
    fiscal_period_end: Optional[str] = Field(default=None, description="회계 분기 끝 (예: Sep/2025)")
    last_year_report_date: Optional[date_type] = Field(default=None, description="작년 같은 분기 발표일")
    last_year_eps: Optional[float] = Field(default=None, description="작년 같은 분기 EPS")


class NasdaqCalendarEarningsFetcher(ApiFetcher[NasdaqCalendarEarningsQueryParams, list[NasdaqCalendarEarningsData]]):
    """Nasdaq Earnings Calendar Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> NasdaqCalendarEarningsQueryParams:
        query = NasdaqCalendarEarningsQueryParams(**params)
        days(query.start_date, query.end_date)   # 기간 검사 (거꾸로 · 너무 김 → 422)
        return query

    @staticmethod
    async def aextract_data(query: NasdaqCalendarEarningsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        dates = days(query.start_date, query.end_date)
        bodies = await asyncio.gather(*(http.amake_json_request(EARNINGS_URL, params={"date": d.isoformat()}, headers=HEADERS)
                                        for d in dates))
        return [row for d, body in zip(dates, bodies) for row in earnings_rows(d, response_rows(body))]

    @staticmethod
    def transform_data(query: NasdaqCalendarEarningsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[NasdaqCalendarEarningsData]:
        return [NasdaqCalendarEarningsData.model_validate(d) for d in data]
