"""DefiLlama provider — 스테이블코인 유통액 (일, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.defillama.stablecoin_supply import DefillamaStablecoinSupplyFetcher

defillama_provider = Provider(
    name="defillama",
    description="DefiLlama — 스테이블코인 유통액",
    website="https://defillama.com/stablecoins",
    fetcher_dict={"StablecoinSupply": DefillamaStablecoinSupplyFetcher},
    cache_ttl=60 * 60,  # 일별 통계 — 실제 캐시는 CACHE_PROVIDERS 에 defillama 가 있을 때만
    closed="약관 — 허락 없이 다시 공개할 수 없다",
)
