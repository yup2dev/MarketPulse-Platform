"""OFR provider — 미 재무부 금융조사국의 금융 스트레스 지수 (일, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.ofr.series import OfrSeriesFetcher

ofr_provider = Provider(
    name="ofr",
    description="미 재무부 OFR — 금융 스트레스 지수",
    website="https://www.financialresearch.gov/financial-stress-index/",
    fetcher_dict={"OfrSeries": OfrSeriesFetcher},
    cache_ttl=6 * 60 * 60,  # 일별 통계 — 실제 캐시는 CACHE_PROVIDERS 에 ofr 가 있을 때만
)
