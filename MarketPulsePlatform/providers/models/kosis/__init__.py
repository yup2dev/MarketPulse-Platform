"""KOSIS provider — 통계청 국가통계포털 OpenAPI (광공업 생산 · 가동률 · 수출입 등, 무료 키 · 분당 200건).

    series.py                       범용 통계표 시계열 — 표준 Series (symbol = 기관/통계표/항목/분류)
    mining_manufacturing_index.py   ┐
    capacity_utilization.py         │ 지표 — 통계표를 고정하고 category 로 고른다
    ict_exports.py                  │
    product_trade.py                ┘
    utils/helpers.py                코드 맵 · 시점 · 값 · symbol · 지표 계산(indicator_rows) · HTTP 한 곳(fetch_rows · fetch_table)
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.kosis.capacity_utilization import KosisCapacityUtilizationFetcher
from MarketPulsePlatform.providers.models.kosis.ict_exports import KosisIctExportsFetcher
from MarketPulsePlatform.providers.models.kosis.mining_manufacturing_index import KosisMiningManufacturingIndexFetcher
from MarketPulsePlatform.providers.models.kosis.product_trade import KosisProductTradeFetcher
from MarketPulsePlatform.providers.models.kosis.series import KosisSeriesFetcher

kosis_provider = Provider(
    name="kosis",
    description="통계청 KOSIS — 국내 산업 · 경제 통계표 시계열 (광공업 생산 · 수출입 · 가동률 등)",
    website="https://kosis.kr/openapi",
    credentials=["api_key"],
    fetcher_dict={
        "KosisSeries": KosisSeriesFetcher,
        "KosisMiningManufacturingIndex": KosisMiningManufacturingIndexFetcher,
        "KosisCapacityUtilization": KosisCapacityUtilizationFetcher,
        "KosisIctExports": KosisIctExportsFetcher,
        "KosisProductTrade": KosisProductTradeFetcher,
    },
    cache_ttl=6 * 60 * 60,  # 월 · 분기 통계 — 실제 캐시는 CACHE_PROVIDERS 에 kosis 가 있을 때만 (분당 200건 제한 완화)
)
