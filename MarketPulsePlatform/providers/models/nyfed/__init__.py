"""NYFED provider — 뉴욕 연준의 자금시장 금리 · 보유 채권 · 역레포 (키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.nyfed.series import NyfedSeriesFetcher

nyfed_provider = Provider(
    name="nyfed",
    description="뉴욕 연준 — SOFR · 연방기금금리 · 보유 채권 · 역레포",
    website="https://markets.newyorkfed.org",
    fetcher_dict={"NyfedSeries": NyfedSeriesFetcher},
    cache_ttl=60 * 60,  # 일별 발표 — 실제 캐시는 CACHE_PROVIDERS 에 nyfed 가 있을 때만
)
