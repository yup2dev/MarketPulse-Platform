"""QuantLib 옵션 가격 · 그릭스 — 서버에서 계산 (외부 API 없음, 키 없음).

QuantLib-Python 문서: https://quantlib-python-docs.readthedocs.io/
  엔진: analytic = Black-Scholes (AnalyticEuropeanEngine) · binomial = CRR 트리 · mc = Monte Carlo (유럽형만)
QuantLib(+14MB)은 계산할 때 import 한다 — 설치 안 된 서버에서도 앱은 뜬다 (pip install QuantLib).
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import ComputeFetcher
from MarketPulsePlatform.providers.models.quantlib.utils.helpers import EVAL_LOCK, price_option
from MarketPulsePlatform.core.standard_models.option_pricing import OptionPricingData, OptionPricingQueryParams


class QuantlibOptionPricingQueryParams(OptionPricingQueryParams):
    pass


class QuantlibOptionPricingData(OptionPricingData):
    pass


class QuantlibOptionPricingFetcher(ComputeFetcher[QuantlibOptionPricingQueryParams, list[QuantlibOptionPricingData]]):
    """QuantlibOptionPricing Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> QuantlibOptionPricingQueryParams:
        return QuantlibOptionPricingQueryParams(**params)

    @staticmethod
    def extract_data(query: QuantlibOptionPricingQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        with EVAL_LOCK:
            return [price_option(query)]

    @staticmethod
    def transform_data(query: QuantlibOptionPricingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[QuantlibOptionPricingData]:
        return [QuantlibOptionPricingData.model_validate(d) for d in data]
