"""KIS 주문 미리보기 — 현금 주문 요청(tr_id · 본문)과 예상 금액을 만들기만 한다. 보내지 않는다. 표준 모델 OrderPreview 의 kis 구현.

사용자 PC 의 exe 에서 도는 LocalFetcher — 계좌번호가 그 PC 에만 있다. 미리보기의 계좌번호는 가린다(1234****-01).
보내기는 helpers.place_order 인데 ORDERS_ENABLED = False 라 막혀 있고, 이 fetcher 는 그것을 부르지 않는다.

공식 문서: https://apiportal.koreainvestment.com — 국내주식 주문/계좌 · 주식주문(현금)
  POST /uapi/domestic-stock/v1/trading/order-cash (실전 매수 TTTC0012U · 매도 TTTC0011U / 모의 VTTC0012U · VTTC0011U)
  본문: CANO · ACNT_PRDT_CD · PDNO · ORD_DVSN(00 지정가 · 01 시장가) · ORD_QTY · ORD_UNPR
받아 오기: 시장가면 현재가(inquire-price)로 예상 금액을 낸다.
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.core.standard_models.order_preview import OrderPreviewData, OrderPreviewQueryParams
from MarketPulsePlatform.providers.models.kis.utils.helpers import (
    ORDERS_ENABLED, PRICE, build_order, kis_env, kis_get, mask_account, num,
)


class KisOrderPreviewQueryParams(OrderPreviewQueryParams):
    """Kis OrderPreview Query."""


class KisOrderPreviewData(OrderPreviewData):
    """Kis OrderPreview Data."""

    account: Optional[str] = Field(default=None, description="계좌 (가림)")
    env: Optional[str] = Field(default=None, description="real · paper")
    tr_id: Optional[str] = Field(default=None, description="보낼 거래 ID")
    request_body: Optional[dict[str, str]] = Field(default=None, description="보낼 본문 (계좌번호 가림)")


class KisOrderPreviewFetcher(LocalFetcher[KisOrderPreviewQueryParams, list[KisOrderPreviewData]]):
    """Kis OrderPreview Fetcher."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisOrderPreviewQueryParams:
        return KisOrderPreviewQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KisOrderPreviewQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        appkey, appsecret, account = require_keys(credentials, "kis", "appkey", "appsecret", "account")
        env = kis_env(credentials)
        order = build_order(account, query.symbol, query.side, query.quantity, query.order_type, query.price, env)
        price = query.price
        if query.order_type == "market":
            path, tr_id = PRICE
            data = await kis_get(path, tr_id, {"fid_cond_mrkt_div_code": "J", "fid_input_iscd": order["body"]["PDNO"]},
                                 appkey, appsecret, env)
            price = num(((data or {}).get("output") or {}).get("stck_prpr"))
        masked = mask_account(account)
        return [{
            "symbol": order["body"]["PDNO"], "side": query.side, "quantity": query.quantity, "order_type": query.order_type,
            "price": price, "estimated_amount": price * query.quantity if price else None,
            "status": "disabled" if not ORDERS_ENABLED else "preview",
            "message": "미리보기입니다. 주문 보내기는 꺼져 있어 실제 주문은 나가지 않습니다.",
            "account": masked, "env": env, "tr_id": order["tr_id"],
            "request_body": {**order["body"], "CANO": masked.split("-")[0]},
        }]

    @staticmethod
    def transform_data(query: KisOrderPreviewQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KisOrderPreviewData]:
        return [KisOrderPreviewData.model_validate(d) for d in data]
