"""CFTC provider — 미국 선물 투기 세력의 주간 포지션 (COT, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.cftc.series import CftcSeriesFetcher

cftc_provider = Provider(
    name="cftc",
    description="CFTC — 선물 투기 세력의 주간 포지션 (COT)",
    website="https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm",
    fetcher_dict={"CftcSeries": CftcSeriesFetcher},
    cache_ttl=6 * 60 * 60,  # 주간 보고 — 실제 캐시는 CACHE_PROVIDERS 에 cftc 가 있을 때만
)
