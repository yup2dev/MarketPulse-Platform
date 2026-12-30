"""미국 국채 입찰 — 이표채(2~30년) 입찰 결과. 표준 모델 TreasuryAuctions 의 treasury 구현.

공식 문서: https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/ · https://www.treasurydirect.gov/webapis/webapisecurities.htm
  요청: GET /od/auctions_query?filter=… (지난 기록) · GET /TA_WS/securities/auctioned?format=json&days=120&type=Note (최근 넉 달)
받아 오기: FiscalData 가 두 달쯤 늦어 최근은 TreasuryDirect 로 메우고, 낙찰 주체별 비중을 계산한다. 물가연동채 · 변동금리채는 뺀다
"""
import asyncio
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.treasury_auctions import TreasuryAuctionsData, TreasuryAuctionsQueryParams
from MarketPulsePlatform.providers.models.treasury.utils.helpers import (
    FISCAL_URL, RECENT_DAYS, RECENT_URL, auction_params, full_page, merge_auctions,
)

#: 기간을 안 주면 최근 며칠
DEFAULT_DAYS = 365


class TreasuryTreasuryAuctionsQueryParams(TreasuryAuctionsQueryParams):
    """TREASURY TreasuryAuctions Query."""

    start_date: Optional[date] = Field(default=None, description="시작일 (YYYY-MM-DD)")
    end_date: Optional[date] = Field(default=None, description="종료일 (YYYY-MM-DD)")


class TreasuryTreasuryAuctionsData(TreasuryAuctionsData):
    """TREASURY TreasuryAuctions Data."""

    cusip: str = Field(description="CUSIP")
    reopening: bool = Field(description="추가 발행인지")
    dealer_pct: Optional[float] = Field(default=None, description="딜러가 떠안은 비중 (%)")
    direct_pct: Optional[float] = Field(default=None, description="직접 입찰 비중 (%)")
    indirect_pct: Optional[float] = Field(default=None, description="간접 입찰 비중 (%)")


class TreasuryTreasuryAuctionsFetcher(ApiFetcher[TreasuryTreasuryAuctionsQueryParams, list[TreasuryTreasuryAuctionsData]]):
    """TREASURY TreasuryAuctions Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> TreasuryTreasuryAuctionsQueryParams:
        """기간을 안 주면 최근 DEFAULT_DAYS 일."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=DEFAULT_DAYS)
        if values.get("end_date") in (None, ""):
            values["end_date"] = date.today()
        return TreasuryTreasuryAuctionsQueryParams(**values)

    @staticmethod
    async def aextract_data(query: TreasuryTreasuryAuctionsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        old, notes, bonds = await asyncio.gather(
            http.amake_json_request(f"{FISCAL_URL}/od/auctions_query", params=auction_params(query.start_date), timeout=60),
            *(http.amake_json_request(RECENT_URL, params={"format": "json", "days": RECENT_DAYS, "type": kind}, timeout=60) for kind in ("Note", "Bond")))
        return merge_auctions(full_page(old), [*notes, *bonds], query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: TreasuryTreasuryAuctionsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[TreasuryTreasuryAuctionsData]:
        return [TreasuryTreasuryAuctionsData.model_validate(d) for d in data]
