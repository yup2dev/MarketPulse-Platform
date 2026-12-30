"""TREASURY provider — 미 재무부의 현금 잔액 · 국채 입찰 (키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.treasury.series import TreasurySeriesFetcher
from MarketPulsePlatform.providers.models.treasury.treasury_auctions import TreasuryTreasuryAuctionsFetcher

treasury_provider = Provider(
    name="treasury",
    description="미 재무부 — 현금 잔액(TGA) · 국채 입찰",
    website="https://fiscaldata.treasury.gov",
    fetcher_dict={"TreasurySeries": TreasurySeriesFetcher, "TreasuryAuctions": TreasuryTreasuryAuctionsFetcher},
    cache_ttl=60 * 60,  # 일별 발표 — 실제 캐시는 CACHE_PROVIDERS 에 treasury 가 있을 때만
)
