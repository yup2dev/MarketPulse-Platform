"""BLS provider — 미 노동통계국 (CPI · 고용 · 임금 · 생산성 계열, 키는 선택 — 있으면 한도가 커진다)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.bls.series import BlsSeriesFetcher
from MarketPulsePlatform.providers.models.bls.series_search import BlsSeriesSearchFetcher

bls_provider = Provider(
    name="bls",
    description="미 노동통계국 BLS — 물가 · 고용 · 임금 계열",
    website="https://www.bls.gov/developers",
    credentials=["api_key"],   # 선택
    fetcher_dict={"BlsSeries": BlsSeriesFetcher, "BlsSearch": BlsSeriesSearchFetcher},
    cache_ttl=6 * 60 * 60,
)
