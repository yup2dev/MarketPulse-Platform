"""NASDAQ Trader 종목 목록 — NASDAQ · NYSE 등 미국 거래소 상장 전 종목 · ETF (공개 파일, 키 없음).

공식: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs
받아 오기: market 이 NASDAQ 이면 nasdaqlisted.txt, 그 밖은 otherlisted.txt 를 받아 시험 종목을 빼고 거래소 · ETF 로 거른다.
"""
from typing import Any, Optional

from pydantic import field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.stock_list import StockListData, StockListQueryParams
from MarketPulsePlatform.providers.models.nasdaqtrader.utils.helpers import (
    MARKETS, NASDAQ_LISTED_URL, OTHER_LISTED_URL, USER_AGENT, listing_rows, parse_directory,
)


class NasdaqtraderStockListQueryParams(StockListQueryParams):
    """NASDAQ Trader Stock List Query."""

    __json_schema_extra__ = {"market": {"choices": MARKETS}}

    @field_validator("market", mode="before")
    @classmethod
    def _market(cls, v: Any) -> str:
        market = str(v or "NASDAQ").upper()
        if market not in MARKETS:
            raise ValueError(f"nasdaqtrader 는 {', '.join(MARKETS)} 만 지원합니다: {v}")
        return market


class NasdaqtraderStockListData(StockListData):
    """NASDAQ Trader Stock List Data."""


class NasdaqtraderStockListFetcher(ApiFetcher[NasdaqtraderStockListQueryParams, list[NasdaqtraderStockListData]]):
    """NASDAQ Trader Stock List Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> NasdaqtraderStockListQueryParams:
        return NasdaqtraderStockListQueryParams(**params)

    @staticmethod
    async def aextract_data(query: NasdaqtraderStockListQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        url = NASDAQ_LISTED_URL if query.market == "NASDAQ" else OTHER_LISTED_URL
        text = await http.amake_text_request(url, headers={"User-Agent": USER_AGENT}, timeout=30)
        return listing_rows(parse_directory(text), query.market, query.asset_class.lower() == "etf")

    @staticmethod
    def transform_data(query: NasdaqtraderStockListQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[NasdaqtraderStockListData]:
        return [NasdaqtraderStockListData.model_validate(d) for d in data]
