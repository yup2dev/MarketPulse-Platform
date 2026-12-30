"""FinMind provider — 대만 상장사 월 매출 (키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.finmind.monthly_revenue import FinmindMonthlyRevenueFetcher

finmind_provider = Provider(
    name="finmind",
    description="FinMind — 대만 상장사 월 매출",
    website="https://finmindtrade.com",
    fetcher_dict={"MonthlyRevenue": FinmindMonthlyRevenueFetcher},
    cache_ttl=6 * 60 * 60,  # 월별 발표 — 실제 캐시는 CACHE_PROVIDERS 에 finmind 가 있을 때만
    closed="약관 — 원자료를 다시 배포할 수 없다",
)
