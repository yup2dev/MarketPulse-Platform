"""EPOCH provider — Epoch AI 가 추적하는 대형 AI 데이터센터 (CC BY, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.epoch.ai_datacenters import EpochAiDatacentersFetcher

epoch_provider = Provider(
    name="epoch",
    description="Epoch AI — 대형 AI 데이터센터의 전력 연표",
    website="https://epoch.ai/data/data-centers",
    fetcher_dict={"AiDatacenters": EpochAiDatacentersFetcher},
    cache_ttl=24 * 60 * 60,  # 가끔 갱신된다 — 실제 캐시는 CACHE_PROVIDERS 에 epoch 가 있을 때만
)
