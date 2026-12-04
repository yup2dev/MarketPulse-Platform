"""표준 모델 FinancialConditions — 금융 여건 — 금융여건지수 · 신용 스프레드 · 소비자 신용 · 연체율 (1행 = 날짜 하나, 그날 관측이 없는 칸은 None)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class FinancialConditionsQueryParams(QueryParams):
    """금융 여건 — 금융여건지수 · 신용 스프레드 · 소비자 신용 · 연체율"""

    date: Optional[date_type] = Field(default=None, description="기준일 — 이날까지의 최근 관측 (비우면 최신)")


class FinancialConditionsData(Data):
    date: date_type = Field(description="관측일")
    nfci: Optional[float] = Field(default=None, description="시카고 연은 금융여건지수 NFCI")
    bbb_spread: Optional[float] = Field(default=None, description="BBB 회사채 스프레드 (%p)")
    aaa_spread: Optional[float] = Field(default=None, description="AAA 회사채 스프레드 (%p)")
    hy_spread: Optional[float] = Field(default=None, description="하이일드 스프레드 (%p)")
    consumer_credit: Optional[float] = Field(default=None, description="소비자 신용 잔액 (십억 달러)")
    credit_card_delinquency: Optional[float] = Field(default=None, description="신용카드 연체율 (%)")
    loan_delinquency: Optional[float] = Field(default=None, description="소비자 대출 연체율 (%)")
    mortgage_delinquency: Optional[float] = Field(default=None, description="주택담보대출 연체율 (%)")
