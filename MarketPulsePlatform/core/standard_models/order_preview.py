"""표준 모델 OrderPreview — 주문을 보내기 전에 만든 요청 · 예상 금액 (1행). 보내지 않는다.

주문 보내기는 provider 쪽 스위치(kis: ORDERS_ENABLED)로 막혀 있다 — 이 모델은 언제나 미리보기다.
"""
from typing import Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class OrderPreviewQueryParams(QueryParams):
    """주문 미리보기"""

    __json_schema_extra__ = {"side": {"choices": ["buy", "sell"]}, "order_type": {"choices": ["limit", "market"]}}

    symbol: str = Field(description="종목 코드")
    side: Literal["buy", "sell"] = Field(description="매수 · 매도")
    quantity: int = Field(ge=1, description="수량")
    order_type: Literal["limit", "market"] = Field(default="limit", description="지정가 · 시장가")
    price: Optional[float] = Field(default=None, gt=0, description="지정가 (시장가면 비운다)")


class OrderPreviewData(Data):
    symbol: str = Field(description="종목 코드")
    side: str = Field(description="매수 · 매도")
    quantity: int = Field(description="수량")
    order_type: str = Field(description="지정가 · 시장가")
    price: Optional[float] = Field(default=None, description="주문 가격 (시장가면 현재가 기준 예상)")
    estimated_amount: Optional[float] = Field(default=None, description="예상 주문 금액")
    status: str = Field(description="disabled — 보내지 않았다")
    message: Optional[str] = Field(default=None, description="안내")
