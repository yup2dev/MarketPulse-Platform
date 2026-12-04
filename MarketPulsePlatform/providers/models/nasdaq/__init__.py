"""Nasdaq provider — Nasdaq.com 공개 캘린더 API (경제 지표 · 실적 발표 일정, 무료, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.nasdaq.calendar_earnings import NasdaqCalendarEarningsFetcher
from MarketPulsePlatform.providers.models.nasdaq.economic_calendar import NasdaqEconomicCalendarFetcher

nasdaq_provider = Provider(
    name="nasdaq",
    description="Nasdaq.com 캘린더 — 경제 지표 · 실적 발표 일정",
    website="https://www.nasdaq.com/market-activity/economic-calendar",
    fetcher_dict={
        "EconomicCalendar": NasdaqEconomicCalendarFetcher,
        "CalendarEarnings": NasdaqCalendarEarningsFetcher,
    },
    cache_ttl=60 * 60,  # 발표 값이 하루 중에 채워진다
)
