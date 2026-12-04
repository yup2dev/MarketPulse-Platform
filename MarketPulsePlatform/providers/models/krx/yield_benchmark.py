"""KRX 국고채 · 시장금리 벤치마크 — pykrx 장외 채권 수익률 (bond.get_otc_treasury_yields), 키 없음.

무료 채권 소스가 마땅치 않아 장외 국고채 수익률의 마지막(최신) 행을 상품 · 만기별 1행으로 낸다
(국고채 1 · 3 · 5 · 10년, 회사채, CD, 콜 …). pykrx 문서: https://github.com/sharebook-kr/pykrx
"""
import logging
from datetime import date
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import LibraryFetcher
from MarketPulsePlatform.providers.models.krx.utils.helpers import benchmark_rows
from MarketPulsePlatform.core.standard_models.bond_yield_benchmark import BondYieldBenchmarkData, BondYieldBenchmarkQueryParams

log = logging.getLogger(__name__)


class KrxBondYieldBenchmarkQueryParams(BondYieldBenchmarkQueryParams):
    pass


class KrxBondYieldBenchmarkData(BondYieldBenchmarkData):
    pass


class KrxBondYieldBenchmarkFetcher(LibraryFetcher[KrxBondYieldBenchmarkQueryParams, list[KrxBondYieldBenchmarkData]]):
    """KrxBondYieldBenchmark Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KrxBondYieldBenchmarkQueryParams:
        return KrxBondYieldBenchmarkQueryParams(**params)

    @staticmethod
    def extract_data(query: KrxBondYieldBenchmarkQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        from pykrx import bond  # pip install pykrx

        out = benchmark_rows(bond.get_otc_treasury_yields(date.today().strftime("%Y%m%d")))
        log.info("[KRX bond] 벤치마크 %d개", len(out))
        return out

    @staticmethod
    def transform_data(query: KrxBondYieldBenchmarkQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KrxBondYieldBenchmarkData]:
        return [KrxBondYieldBenchmarkData.model_validate(d) for d in data]
