"""KALSHI provider — 예측시장 가격으로 본 FOMC 금리 결정 확률 (키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.kalshi.fed_odds import KalshiFedOddsFetcher

kalshi_provider = Provider(
    name="kalshi",
    description="Kalshi — 예측시장의 FOMC 금리 결정 확률",
    website="https://kalshi.com",
    fetcher_dict={"FedOdds": KalshiFedOddsFetcher},
    cache_ttl=10 * 60,  # 장중에 바뀐다 — 실제 캐시는 CACHE_PROVIDERS 에 kalshi 가 있을 때만
    closed="약관 — 재배포를 허용하는지 원문으로 확인하지 못했다",
)
