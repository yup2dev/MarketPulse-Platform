"""NASDAQ Trader provider — 미국 거래소(NASDAQ · NYSE · ARCA …) 상장 전 종목 · ETF (공개 파일, 무료, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.nasdaqtrader.stock_list import NasdaqtraderStockListFetcher

nasdaqtrader_provider = Provider(
    name="nasdaqtrader",
    description="NASDAQ Trader Symbol Directory — 미국 거래소 상장 전 종목 · ETF",
    website="https://www.nasdaqtrader.com",
    fetcher_dict={"StockList": NasdaqtraderStockListFetcher},
    cache_ttl=24 * 60 * 60,  # 하루 한 번 갱신되는 파일
)
