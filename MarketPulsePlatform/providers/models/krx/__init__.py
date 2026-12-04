"""KRX provider — KOSPI · KOSDAQ 전 종목 · ETF 목록, 국고채 벤치마크 (무료, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.krx.stock_list import KrxStockListFetcher
from MarketPulsePlatform.providers.models.krx.yield_benchmark import KrxBondYieldBenchmarkFetcher

krx_provider = Provider(
    name="krx",
    description="KRX — KOSPI · KOSDAQ 전 종목 · ETF 목록, 국고채 벤치마크 (무료)",
    website="http://data.krx.co.kr",
    fetcher_dict={
        "StockList": KrxStockListFetcher,
        "BondYieldBenchmark": KrxBondYieldBenchmarkFetcher,
    },
    cache_ttl=24 * 60 * 60,  # 종목 목록은 하루 한 번이면 된다 — 실제 캐시는 CACHE_PROVIDERS 에 krx 가 있을 때만
)
