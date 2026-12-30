"""FINRA provider — 미국 증권사 고객의 마진부채 · 예탁 현금 (월, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.finra.series import FinraSeriesFetcher

finra_provider = Provider(
    name="finra",
    description="FINRA — 미국 마진부채 · 고객 예탁 현금",
    website="https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics",
    fetcher_dict={"FinraSeries": FinraSeriesFetcher},
    cache_ttl=6 * 60 * 60,  # 월별 통계 — 실제 캐시는 CACHE_PROVIDERS 에 finra 가 있을 때만
    closed="약관 — 서면 동의 없이 표시 · 배포할 수 없다",
)
