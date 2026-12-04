"""Alpha Vantage provider — 미국 주식 시세 · 가격 이력 · 회사 개요 · 환율 · 암호화폐 (무료 키, 하루 호출 한도가 작다)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.alphavantage.crypto_historical import AlphaVantageCryptoHistoricalFetcher
from MarketPulsePlatform.providers.models.alphavantage.currency_historical import AlphaVantageCurrencyHistoricalFetcher
from MarketPulsePlatform.providers.models.alphavantage.fx_rate import AlphaVantageFxRateFetcher
from MarketPulsePlatform.providers.models.alphavantage.equity_historical import AlphaVantageEquityHistoricalFetcher
from MarketPulsePlatform.providers.models.alphavantage.profile import AlphaVantageEquityInfoFetcher
from MarketPulsePlatform.providers.models.alphavantage.quote import AlphaVantageEquityQuoteFetcher

alphavantage_provider = Provider(
    name="alphavantage",
    description="Alpha Vantage — 주식 · 환율 · 암호화폐",
    website="https://www.alphavantage.co",
    credentials=["api_key"],
    fetcher_dict={
        "EquityQuote": AlphaVantageEquityQuoteFetcher,
        "EquityTimeseries": AlphaVantageEquityHistoricalFetcher,
        "EquityInfo": AlphaVantageEquityInfoFetcher,
        "ForexRates": AlphaVantageFxRateFetcher,
        "CurrencyHistorical": AlphaVantageCurrencyHistoricalFetcher,
        "CryptoHistorical": AlphaVantageCryptoHistoricalFetcher,
    },
    cache_ttl=60 * 60,  # 호출 한도가 작아 길게 — 실제 캐시는 CACHE_PROVIDERS 에 alphavantage 가 있을 때만
)
