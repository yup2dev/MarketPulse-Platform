"""표준 모델 InstitutionalHoldings — 기관 하나의 13F 포트폴리오 (요약 + 보유 종목)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams
from MarketPulsePlatform.core.standard_models.institution_list import InstitutionInfo


class InstitutionalHoldingsQueryParams(QueryParams):
    """기관 보유 현황"""

    institution_key: str = Field(description="기관 식별자 (예: berkshire, bridgewater)")
    limit: Optional[int] = Field(default=50, description="최대 보유 종목 수")
    summary_only: bool = Field(default=False, description="True 면 종목 목록 없이 요약만")
    period: Optional[str] = Field(default=None, description="보고 분기말 (YYYY-MM-DD, SEC reportDate). 비우면 최신 분기")


class HoldingData(Data):
    """보유 종목 한 줄."""

    ticker: Optional[str] = Field(default=None, description="종목 심볼")
    cusip: Optional[str] = Field(default=None, description="CUSIP")
    name: Optional[str] = Field(default=None, description="종목명")
    shares: Optional[int] = Field(default=None, description="보유 주식 수")
    value: Optional[float] = Field(default=None, description="보유 가치 ($천)")
    percentage: Optional[float] = Field(default=None, description="포트폴리오 비중 (%)")
    change_shares: Optional[int] = Field(default=None, description="전분기 대비 주식 수 변화")
    change_pct: Optional[float] = Field(default=None, description="전분기 대비 변화율 (%)")
    action: Optional[str] = Field(default=None, description="변화 유형 (New · Add · Reduce · Sell)")


class InstitutionalHoldingsData(Data):
    institution: Optional[InstitutionInfo] = Field(default=None, description="기관 정보")
    period: Optional[str] = Field(default=None, description="보고 분기 (YYYY-MM-DD)")
    total_value: Optional[float] = Field(default=None, description="총 보유 가치 ($천)")
    total_holdings: Optional[int] = Field(default=None, description="총 보유 종목 수")
    holdings: list[HoldingData] = Field(default_factory=list, description="보유 종목")
    prev_holdings: list[HoldingData] = Field(default_factory=list, description="전분기 보유 종목")
