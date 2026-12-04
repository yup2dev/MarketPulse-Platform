"""ECOS provider — 한국은행 경제통계시스템 (기준금리 · 물가 · 국고채 · GDP 등 국내 거시 지표, 무료 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.ecos.series import EcosSeriesFetcher

ecos_provider = Provider(
    name="ecos",
    description="한국은행 경제통계시스템 — 기준금리 · 물가 · 국고채 · GDP 등 국내 거시 지표",
    website="https://ecos.bok.or.kr",
    credentials=["api_key"],
    fetcher_dict={"EcosSeries": EcosSeriesFetcher},
    cache_ttl=6 * 60 * 60,  # 일 · 월별 통계 — 실제 캐시는 CACHE_PROVIDERS 에 ecos 가 있을 때만
)
