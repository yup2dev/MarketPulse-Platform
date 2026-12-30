"""대안 데이터 국채 입찰 — 미국 이표채 입찰 결과. 표준 모델 TreasuryAuctions 의 altdata 구현.

원출처: https://www.treasurydirect.gov/auctions/announcements-data-results/ · https://fiscaldata.treasury.gov
받아 오기: 같은 만기의 직전 여섯 번 평균과 견준 응찰률을 붙인다. 물가연동채 · 변동금리채는 뺀다
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ComputeFetcher
from MarketPulsePlatform.core.standard_models.treasury_auctions import TreasuryAuctionsData, TreasuryAuctionsQueryParams
from MarketPulsePlatform.providers.models.altdata.utils.tables import auction_rows


class AltdataTreasuryAuctionsQueryParams(TreasuryAuctionsQueryParams):
    """ALTDATA TreasuryAuctions Query."""

    limit: int = Field(default=40, ge=1, le=500, description="최근 몇 건")


class AltdataTreasuryAuctionsData(TreasuryAuctionsData):
    """ALTDATA TreasuryAuctions Data."""

    cusip: str = Field(description="CUSIP")
    reopening: bool = Field(description="추가 발행인지")
    cover_vs_avg: Optional[float] = Field(default=None, description="응찰률 − 같은 만기 직전 여섯 번 평균")
    dealer_pct: Optional[float] = Field(default=None, description="딜러가 떠안은 비중 (%) — 높으면 수요가 약했다")
    direct_pct: Optional[float] = Field(default=None, description="직접 입찰 비중 (%)")
    indirect_pct: Optional[float] = Field(default=None, description="간접 입찰 비중 (%) — 해외 중앙은행 등")


class AltdataTreasuryAuctionsFetcher(ComputeFetcher[AltdataTreasuryAuctionsQueryParams, list[AltdataTreasuryAuctionsData]]):
    """ALTDATA TreasuryAuctions Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AltdataTreasuryAuctionsQueryParams:
        return AltdataTreasuryAuctionsQueryParams(**params)

    @staticmethod
    def extract_data(query: AltdataTreasuryAuctionsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return auction_rows(query.limit)

    @staticmethod
    def transform_data(query: AltdataTreasuryAuctionsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[AltdataTreasuryAuctionsData]:
        return [AltdataTreasuryAuctionsData.model_validate(d) for d in data]
