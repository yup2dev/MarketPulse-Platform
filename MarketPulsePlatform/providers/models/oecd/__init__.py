"""OECD provider — OECD Data API (SDMX): 물가 · 실업 · 금리 · 주가 · 경기선행 · 주택 가격 · GDP · GDP 전망 (나라별, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.oecd.indicators import (
    OecdConsumerPriceIndexFetcher, OecdUnemploymentFetcher, OecdCountryInterestRatesFetcher, OecdSharePriceIndexFetcher, OecdCompositeLeadingIndicatorFetcher, OecdHousePriceIndexFetcher, OecdGdpRealFetcher, OecdGdpNominalFetcher, OecdGdpForecastFetcher,
)

oecd_provider = Provider(
    name="oecd",
    description="OECD — 나라별 거시 지표 (물가 · 실업 · 금리 · 주가 · 경기선행 · 주택 · GDP · 전망)",
    website="https://data-explorer.oecd.org",
    fetcher_dict={
        "ConsumerPriceIndex": OecdConsumerPriceIndexFetcher,
        "Unemployment": OecdUnemploymentFetcher,
        "CountryInterestRates": OecdCountryInterestRatesFetcher,
        "SharePriceIndex": OecdSharePriceIndexFetcher,
        "CompositeLeadingIndicator": OecdCompositeLeadingIndicatorFetcher,
        "HousePriceIndex": OecdHousePriceIndexFetcher,
        "GdpReal": OecdGdpRealFetcher,
        "GdpNominal": OecdGdpNominalFetcher,
        "GdpForecast": OecdGdpForecastFetcher,
    },
    cache_ttl=12 * 60 * 60,  # 월 · 분기 통계
)
