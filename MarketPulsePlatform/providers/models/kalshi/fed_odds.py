"""Kalshi FOMC 금리 확률 — 다가오는 회의마다 인하 · 동결 · 인상. 표준 모델 FedOdds 의 kalshi 구현.

공식 문서: https://docs.kalshi.com/api-reference/events/get-events
  요청: GET /trade-api/v2/events?series_ticker=KXFEDDECISION&status=open&with_nested_markets=true
  응답: {events: [{strike_date, markets: [{ticker: …-H25, yes_bid_dollars, yes_ask_dollars, volume_fp}]}]}
받아 오기: 호가 가운데 값을 회의마다 합이 1 이 되게 나눈다. 지난 확률은 주지 않는다 — 추이는 받을 때마다 쌓아야 한다
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.fed_odds import FedOddsData, FedOddsQueryParams
from MarketPulsePlatform.providers.models.kalshi.utils.helpers import EVENTS_PARAMS, EVENTS_URL, odds_rows


class KalshiFedOddsQueryParams(FedOddsQueryParams):
    """KALSHI FedOdds Query."""


class KalshiFedOddsData(FedOddsData):
    """KALSHI FedOdds Data."""

    volume: Optional[float] = Field(default=None, description="지금까지 거래된 계약 수 — 적으면 확률을 덜 믿는다")


class KalshiFedOddsFetcher(ApiFetcher[KalshiFedOddsQueryParams, list[KalshiFedOddsData]]):
    """KALSHI FedOdds Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KalshiFedOddsQueryParams:
        return KalshiFedOddsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KalshiFedOddsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return odds_rows(await http.amake_json_request(EVENTS_URL, params=EVENTS_PARAMS))

    @staticmethod
    def transform_data(query: KalshiFedOddsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KalshiFedOddsData]:
        return [KalshiFedOddsData.model_validate(d) for d in data]
