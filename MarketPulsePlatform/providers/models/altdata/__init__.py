"""대안 데이터 provider — 공개 원출처에서 모아 둔 로컬 SQLite(altdata.db)를 읽는다. 수집은 앱 밖(배치)에서 한다."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.altdata.dataset_catalog import AltdataDatasetCatalogFetcher
from MarketPulsePlatform.providers.models.altdata.futures_positioning import AltdataFuturesPositioningFetcher
from MarketPulsePlatform.providers.models.altdata.themes import AltdataThemeSeriesFetcher
from MarketPulsePlatform.providers.models.altdata.treasury_auctions import AltdataTreasuryAuctionsFetcher

altdata_provider = Provider(
    name="altdata",
    description="대안 데이터 — 해상 통항 · 마진부채 · 유동성 · 선물 포지션 · 국채 입찰 · AI 데이터센터",
    website="https://portwatch.imf.org",
    fetcher_dict={
        "ThemeSeries": AltdataThemeSeriesFetcher,
        "FuturesPositioning": AltdataFuturesPositioningFetcher,
        "TreasuryAuctions": AltdataTreasuryAuctionsFetcher,
        "DatasetCatalog": AltdataDatasetCatalogFetcher,
    },
)
