"""KRX 종목 · ETF 목록 — 로그인 없는 공개 소스.

  주식: KRX KIND 상장법인목록 다운로드 (회사명 · 종목코드 · 업종) — http://kind.krx.co.kr/corpgeneral/corpList.do
  ETF : Naver Finance etfItemList (전 ETF 코드 · 이름)          — https://finance.naver.com/api/sise/etfItemList.nhn
KRX 데이터 포털(pykrx)이 로그인을 요구하게 되어 이 둘을 쓴다. 키 없음.
KIND 응답은 HTML 표라 pandas.read_html 로 읽는다 (pandas · lxml 필요 — 워커 스레드에서).
"""
import asyncio
import logging
from typing import Any, Optional

from pydantic import field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.providers.models.krx.utils.helpers import (
    KIND_URL, MARKETS, NAVER_ETF_URL, USER_AGENT, etf_rows, parse_kind,
)
from MarketPulsePlatform.core.standard_models.stock_list import StockListData, StockListQueryParams

log = logging.getLogger(__name__)


class KrxStockListQueryParams(StockListQueryParams):
    @field_validator("market", mode="before")
    @classmethod
    def _market(cls, v: Any) -> str:
        market = str(v or "KOSPI").upper()
        if market not in MARKETS:
            raise ValueError(f"krx 는 {', '.join(MARKETS)} 만 지원합니다: {v}")
        return market


class KrxStockListData(StockListData):
    pass


class KrxStockListFetcher(ApiFetcher[KrxStockListQueryParams, list[KrxStockListData]]):
    """KrxStockList Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KrxStockListQueryParams:
        return KrxStockListQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KrxStockListQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        if query.asset_class.lower() == "etf":
            body = await http.amake_json_request(NAVER_ETF_URL, headers={"User-Agent": USER_AGENT, "Referer": "https://finance.naver.com/"})
            return etf_rows(body)
        html = await http.amake_text_request(
            KIND_URL, params={"method": "download", "marketType": MARKETS[query.market]}, headers={"User-Agent": USER_AGENT},
        )
        rows = await asyncio.to_thread(parse_kind, html, query.market)
        log.info("[KRX/KIND] %s 종목 %d개", query.market, len(rows))
        return rows

    @staticmethod
    def transform_data(query: KrxStockListQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KrxStockListData]:
        return [KrxStockListData.model_validate(d) for d in data]