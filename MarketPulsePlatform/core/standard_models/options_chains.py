"""표준 모델 OptionsChains — 옵션 체인 (1행 = 계약 하나)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class OptionsChainsQueryParams(QueryParams):
    """옵션 체인"""

    symbol: str = Field(description="기초자산 종목 코드")
    expiration: Optional[date_type] = Field(default=None, description="만기일 (비우면 전체)")
    limit: int = Field(default=250, ge=1, description="최대 계약 수")


class OptionsChainsData(Data):
    underlying_symbol: str = Field(description="기초자산 종목 코드")
    contract_symbol: str = Field(description="계약 코드")
    expiration: date_type = Field(description="만기일")
    strike: float = Field(description="행사가")
    option_type: str = Field(description="call · put")
    bid: Optional[float] = Field(default=None, description="매수 호가")
    ask: Optional[float] = Field(default=None, description="매도 호가")
    last_price: Optional[float] = Field(default=None, description="마지막 체결가 (당일 종가)")
    volume: Optional[float] = Field(default=None, description="거래량")
    open_interest: Optional[float] = Field(default=None, description="미결제약정")
    implied_volatility: Optional[float] = Field(default=None, description="내재변동성 (비율)")
    delta: Optional[float] = Field(default=None, description="델타")
    gamma: Optional[float] = Field(default=None, description="감마")
    theta: Optional[float] = Field(default=None, description="세타")
    vega: Optional[float] = Field(default=None, description="베가")
