"""Polygon 호가 (근사) — 최근 NBBO 300건을 가격 단계로 묶는다. 비거나 실패하면 스냅샷의 최우선 호가 한 단계.

Polygon REST 에는 주식 L2 호가가 없어 NBBO 이력으로 근사한다 (MarketPulse 방식).

공식 문서: https://polygon.io/docs/rest — 키: polygon_api_key (환경 변수 POLYGON_API_KEY)
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import MpError, add_warning, require_key
from MarketPulsePlatform.core.standard_models.orderbook import OrderbookData, OrderbookQueryParams
from MarketPulsePlatform.providers.models.polygon.utils.helpers import QUOTES_URL, SNAPSHOT_URL, book_from_quotes, book_from_snapshot, check


class PolygonOrderbookQueryParams(OrderbookQueryParams):
    """Polygon Orderbook Query."""


class PolygonOrderbookData(OrderbookData):
    """Polygon Orderbook Data."""

    source: Optional[str] = Field(default=None, description="출처 (quotes 이력 묶음 · snapshot 최우선 호가)")


class PolygonOrderbookFetcher(ApiFetcher[PolygonOrderbookQueryParams, list[PolygonOrderbookData]]):
    """Polygon Orderbook Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> PolygonOrderbookQueryParams:
        return PolygonOrderbookQueryParams(**params)

    @staticmethod
    async def aextract_data(query: PolygonOrderbookQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        api_key = require_key(credentials, "polygon")
        try:
            body = check(await http.amake_json_request(QUOTES_URL.format(symbol=symbol),
                                                       params={"order": "desc", "limit": 300, "apiKey": api_key}, timeout=15))
            rows = book_from_quotes(symbol, body.get("results") or [], query.depth)
            if rows:
                return rows
        except MpError as exc:
            add_warning(f"NBBO 이력을 받지 못해 스냅샷 최우선 호가로 대신합니다: {exc}")
        body = await http.amake_json_request(SNAPSHOT_URL.format(symbol=symbol), params={"apiKey": api_key}, timeout=15)
        return book_from_snapshot(symbol, body)

    @staticmethod
    def transform_data(query: PolygonOrderbookQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[PolygonOrderbookData]:
        return [PolygonOrderbookData.model_validate(d) for d in data]
