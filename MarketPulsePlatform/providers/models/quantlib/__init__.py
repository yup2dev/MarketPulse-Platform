"""QuantLib provider — 옵션 가격 · 그릭스를 서버에서 계산 (외부 API 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.quantlib.option_pricing import QuantlibOptionPricingFetcher

quantlib_provider = Provider(
    name="quantlib",
    description="QuantLib — 옵션 가격 · 그릭스 계산 (외부 API 없음)",
    website="https://www.quantlib.org",
    fetcher_dict={"OptionPricing": QuantlibOptionPricingFetcher},
)
