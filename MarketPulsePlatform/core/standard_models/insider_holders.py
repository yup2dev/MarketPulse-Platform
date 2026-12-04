"""표준 모델 InsiderHolders — 내부자 보유 현황 (1행 = 내부자 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InsiderHoldersQueryParams(QueryParams):
    """내부자 보유 현황"""

    symbol: str = Field(description="종목 코드")


class InsiderHoldersData(Data):
    symbol: str = Field(description="종목 코드")
    name: str = Field(description="내부자 이름")
    position: Optional[str] = Field(default=None, description="직위")
    latest_transaction: Optional[str] = Field(default=None, description="최근 거래 (provider 표기)")
    latest_transaction_date: Optional[date_type] = Field(default=None, description="최근 거래일")
    shares_owned_directly: Optional[float] = Field(default=None, description="직접 보유 주식 수")
    shares_owned_indirectly: Optional[float] = Field(default=None, description="간접 보유 주식 수")
