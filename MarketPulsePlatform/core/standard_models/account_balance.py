"""표준 모델 AccountBalance — 증권 계좌의 보유 종목 (1행 = 종목 하나). 계좌 요약은 metadata.

사용자 본인 계좌라 키가 그 사람 PC 에만 있다 — 이 표준을 구현하는 fetcher 는 LocalFetcher 다 (서버는 키를 모른다).
metadata: cash(예수금) · total_value(총평가) · stock_value · purchase_amount · profit_loss · holdings · currency
"""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class AccountBalanceQueryParams(QueryParams):
    """내 계좌 잔고"""


class AccountBalanceData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    quantity: int = Field(description="보유 수량")
    avg_price: Optional[float] = Field(default=None, description="평균 매입가")
    last_price: Optional[float] = Field(default=None, description="현재가")
    market_value: Optional[float] = Field(default=None, description="평가금액")
    profit_loss: Optional[float] = Field(default=None, description="평가손익")
    profit_loss_rate: Optional[float] = Field(default=None, description="수익률 (%)")
    weight: Optional[float] = Field(default=None, description="주식 평가액 중 비중 (%)")
