"""표준 모델 InsiderTrading — 내부자 거래 (1행 = 거래 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class InsiderTradingQueryParams(QueryParams):
    """내부자 거래"""

    symbol: str = Field(description="종목 코드")
    limit: int = Field(default=100, ge=1, description="최대 거래 수")


class InsiderTradingData(Data):
    symbol: str = Field(description="종목 코드")
    transaction_date: Optional[date_type] = Field(default=None, description="거래일")
    owner_name: Optional[str] = Field(default=None, description="내부자 이름")
    owner_title: Optional[str] = Field(default=None, description="내부자 직위")
    transaction_type: Optional[str] = Field(default=None, description="거래 종류 (provider 표기)")
    shares: Optional[float] = Field(default=None, description="주식 수")
    value: Optional[float] = Field(default=None, description="거래 금액")
