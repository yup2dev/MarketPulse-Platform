"""KIS 내 계좌 잔고 — 보유 종목 · 평가손익 · 비중 + 계좌 요약(예수금 · 총평가). 표준 모델 AccountBalance 의 kis 구현.

사용자 PC 의 exe 에서 도는 LocalFetcher — 키(kis_appkey · kis_appsecret · kis_account · kis_env)는 그 PC 의 키 저장소에서
(worker/keys.py) 읽고 서버로 보내지 않는다. 서버는 결과 행만 받는다 (캐시하지 않는다).

공식 문서: https://apiportal.koreainvestment.com — 국내주식 주문/계좌 · 주식잔고조회
  요청: GET /uapi/domestic-stock/v1/trading/inquire-balance (실전 TTTC8434R · 모의 VTTC8434R) CANO · ACNT_PRDT_CD …
  응답: output1[{pdno · prdt_name · hldg_qty · pchs_avg_pric · prpr · evlu_amt · evlu_pfls_amt · evlu_pfls_rt …}]
        output2[{dnca_tot_amt · tot_evlu_amt · scts_evlu_amt · evlu_pfls_smtl_amt …}] · ctx_area_fk100/nk100 (연속 조회)
받아 오기: 연속 조회로 전부 → 수량 0 은 빼고 평가금액 순 · 비중(%) 붙이기 (helpers.balance).
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher, MetaResult
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.core.standard_models.account_balance import AccountBalanceData, AccountBalanceQueryParams
from MarketPulsePlatform.providers.models.kis.utils.helpers import balance, kis_env


class KisAccountBalanceQueryParams(AccountBalanceQueryParams):
    """Kis AccountBalance Query."""


class KisAccountBalanceData(AccountBalanceData):
    """Kis AccountBalance Data."""

    orderable_quantity: Optional[int] = Field(default=None, description="주문 가능 수량")
    change_percent: Optional[float] = Field(default=None, description="오늘 등락률 (%)")
    purchase_amount: Optional[float] = Field(default=None, description="매입금액")


class KisAccountBalanceFetcher(LocalFetcher[KisAccountBalanceQueryParams, list[KisAccountBalanceData]]):
    """Kis AccountBalance Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisAccountBalanceQueryParams:
        return KisAccountBalanceQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KisAccountBalanceQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        appkey, appsecret, account = require_keys(credentials, "kis", "appkey", "appsecret", "account")
        holdings, summary = await balance(account, appkey, appsecret, kis_env(credentials))
        return {"rows": holdings, "metadata": {**summary, "env": kis_env(credentials)}}

    @staticmethod
    def transform_data(query: KisAccountBalanceQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KisAccountBalanceData]]:
        return MetaResult(result=[KisAccountBalanceData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
