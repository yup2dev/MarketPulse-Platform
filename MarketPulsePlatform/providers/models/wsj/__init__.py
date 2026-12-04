"""WSJ provider — 미국 ETF 등락 상위 (WSJ 공개 JSON, 키 없음, 공식 문서 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.wsj.etf_movers import WsjETFActiveFetcher, WsjETFGainersFetcher, WsjETFLosersFetcher

wsj_provider = Provider(
    name="wsj",
    description="Wall Street Journal — ETF 상승 · 하락 · 거래 상위",
    website="https://www.wsj.com/market-data/mutualfunds-etfs",
    fetcher_dict={"ETFGainers": WsjETFGainersFetcher, "ETFLosers": WsjETFLosersFetcher, "ETFActive": WsjETFActiveFetcher},
    cache_ttl=15 * 60,
)
