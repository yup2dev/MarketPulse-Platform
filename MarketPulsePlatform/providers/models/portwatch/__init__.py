"""PortWatch provider — IMF 의 해상 통로 하루 통항 척수 (키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.portwatch.series import PortwatchSeriesFetcher

portwatch_provider = Provider(
    name="portwatch",
    description="IMF PortWatch — 해상 통로 하루 통항 척수",
    website="https://portwatch.imf.org",
    fetcher_dict={"PortwatchSeries": PortwatchSeriesFetcher},
    cache_ttl=6 * 60 * 60,  # 며칠 늦게 갱신되는 일별 통계 — 실제 캐시는 CACHE_PROVIDERS 에 portwatch 가 있을 때만
)
