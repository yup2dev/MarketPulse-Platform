"""WSJ ETF 등락 상위 — 상승률 · 하락률 · 거래 활발 (WSJ 공개 JSON, 공식 문서 없음 · 칸 이름 확인 안 됨).

키 없음. 엔드포인트 · 칸 이름은 utils/helpers 참고.
"""
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.etf_gainers import ETFGainersData, ETFGainersQueryParams
from MarketPulsePlatform.core.standard_models.etf_losers import ETFLosersData, ETFLosersQueryParams
from MarketPulsePlatform.core.standard_models.etf_active import ETFActiveData, ETFActiveQueryParams
from MarketPulsePlatform.providers.models.wsj.utils.helpers import HEADERS, MOVERS_URL, mover_rows, movers_params


class WsjETFGainersQueryParams(ETFGainersQueryParams):
    """WSJ ETFGainers Query."""


class WsjETFGainersData(ETFGainersData):
    """WSJ ETFGainers Data."""


class WsjETFGainersFetcher(ApiFetcher[WsjETFGainersQueryParams, list[WsjETFGainersData]]):
    """WSJ ETFGainers Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> WsjETFGainersQueryParams:
        return WsjETFGainersQueryParams(**params)

    @staticmethod
    async def aextract_data(query: WsjETFGainersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        body = await http.amake_json_request(MOVERS_URL, params=movers_params("ETFGainers", query.limit), headers=HEADERS, timeout=30)
        return mover_rows(body, query.limit)

    @staticmethod
    def transform_data(query: WsjETFGainersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[WsjETFGainersData]:
        return [WsjETFGainersData.model_validate(d) for d in data]


class WsjETFLosersQueryParams(ETFLosersQueryParams):
    """WSJ ETFLosers Query."""


class WsjETFLosersData(ETFLosersData):
    """WSJ ETFLosers Data."""


class WsjETFLosersFetcher(ApiFetcher[WsjETFLosersQueryParams, list[WsjETFLosersData]]):
    """WSJ ETFLosers Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> WsjETFLosersQueryParams:
        return WsjETFLosersQueryParams(**params)

    @staticmethod
    async def aextract_data(query: WsjETFLosersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        body = await http.amake_json_request(MOVERS_URL, params=movers_params("ETFLosers", query.limit), headers=HEADERS, timeout=30)
        return mover_rows(body, query.limit)

    @staticmethod
    def transform_data(query: WsjETFLosersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[WsjETFLosersData]:
        return [WsjETFLosersData.model_validate(d) for d in data]


class WsjETFActiveQueryParams(ETFActiveQueryParams):
    """WSJ ETFActive Query."""


class WsjETFActiveData(ETFActiveData):
    """WSJ ETFActive Data."""


class WsjETFActiveFetcher(ApiFetcher[WsjETFActiveQueryParams, list[WsjETFActiveData]]):
    """WSJ ETFActive Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> WsjETFActiveQueryParams:
        return WsjETFActiveQueryParams(**params)

    @staticmethod
    async def aextract_data(query: WsjETFActiveQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        body = await http.amake_json_request(MOVERS_URL, params=movers_params("ETFActive", query.limit), headers=HEADERS, timeout=30)
        return mover_rows(body, query.limit)

    @staticmethod
    def transform_data(query: WsjETFActiveQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[WsjETFActiveData]:
        return [WsjETFActiveData.model_validate(d) for d in data]
