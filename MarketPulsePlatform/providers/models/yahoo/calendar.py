"""Yahoo 회사 일정 — Ticker.calendar (실적 발표일 · 배당락일 · 배당 지급일, 실적 추정 포함).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.company_calendar import CompanyCalendarData, CompanyCalendarQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import calendar_rows


class YahooCompanyCalendarQueryParams(CompanyCalendarQueryParams):
    """Yahoo CompanyCalendar Query."""


class YahooCompanyCalendarData(CompanyCalendarData):
    """Yahoo CompanyCalendar Data."""

    eps_avg: Optional[float] = Field(default=None, description="EPS 추정 평균 (실적 발표일)")
    eps_low: Optional[float] = Field(default=None, description="EPS 추정 최저")
    eps_high: Optional[float] = Field(default=None, description="EPS 추정 최고")
    revenue_avg: Optional[float] = Field(default=None, description="매출 추정 평균")
    revenue_low: Optional[float] = Field(default=None, description="매출 추정 최저")
    revenue_high: Optional[float] = Field(default=None, description="매출 추정 최고")


class YahooCompanyCalendarFetcher(LocalFetcher[YahooCompanyCalendarQueryParams, list[YahooCompanyCalendarData]]):
    """Yahoo CompanyCalendar Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooCompanyCalendarQueryParams:
        return YahooCompanyCalendarQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooCompanyCalendarQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return calendar_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).calendar)

    @staticmethod
    def transform_data(query: YahooCompanyCalendarQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooCompanyCalendarData]:
        return [YahooCompanyCalendarData.model_validate(d) for d in data]
