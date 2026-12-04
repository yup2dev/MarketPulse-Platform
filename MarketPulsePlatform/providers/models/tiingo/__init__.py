"""Tiingo provider — 미국 주식 일봉 (수정 종가 · 배당 · 분할, 무료 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.tiingo.equity_historical import TiingoEquityHistoricalFetcher

tiingo_provider = Provider(
    name="tiingo",
    description="Tiingo — 미국 주식 일봉 (수정 종가 · 배당 · 분할)",
    website="https://www.tiingo.com",
    credentials=["api_key"],
    fetcher_dict={"EquityHistorical": TiingoEquityHistoricalFetcher},
    cache_ttl=6 * 60 * 60,  # 일봉 — 실제 캐시는 CACHE_PROVIDERS 에 tiingo 가 있을 때만
)
