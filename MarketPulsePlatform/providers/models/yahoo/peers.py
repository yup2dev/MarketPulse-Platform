"""Yahoo 비슷한 종목 — Yahoo 추천 종목 API (yfinance 에 없어 직접 부른다, exe 에서).

  GET https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/{SYMBOL}
  → {"finance": {"result": [{"symbol", "recommendedSymbols": [{"symbol", "score"}]}]}}
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.equity_peers import EquityPeersData, EquityPeersQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import PEERS_URL, USER_AGENT, peer_rows


class YahooEquityPeersQueryParams(EquityPeersQueryParams):
    """Yahoo Equity Peers Query."""


class YahooEquityPeersData(EquityPeersData):
    """Yahoo Equity Peers Data."""

    score: Optional[float] = Field(default=None, description="Yahoo 추천 점수")


class YahooEquityPeersFetcher(LocalFetcher[YahooEquityPeersQueryParams, list[YahooEquityPeersData]]):
    """Yahoo Equity Peers Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityPeersQueryParams:
        return YahooEquityPeersQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityPeersQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        body = http.make_json_request(PEERS_URL.format(symbol=query.symbol.upper()), headers={"User-Agent": USER_AGENT}, timeout=15)
        return peer_rows(body)

    @staticmethod
    def transform_data(query: YahooEquityPeersQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityPeersData]:
        return [YahooEquityPeersData.model_validate(d) for d in data]
