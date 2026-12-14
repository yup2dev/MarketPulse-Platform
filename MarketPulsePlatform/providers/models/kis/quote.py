"""KIS 국내주식 현재가 — 현재가 · 등락 · 거래량 · PER/PBR · 시가총액 · 52주 고저 (쉼표로 여러 종목). 표준 모델 EquityQuote 의 kis 구현.

사용자 PC 의 exe 에서 도는 LocalFetcher — KIS 키는 그 PC 의 키 저장소(worker/keys.py)에만 있다. 운영 서버에는 KIS 키를 두지 않는다.

공식 문서: https://apiportal.koreainvestment.com — 국내주식 기본시세 · 주식현재가 시세
  요청: GET /uapi/domestic-stock/v1/quotations/inquire-price (FHKST01010100) FID_COND_MRKT_DIV_CODE=J · FID_INPUT_ISCD=종목코드
  응답: output{stck_prpr · prdy_ctrt · prdy_vrss_sign · acml_vol · per · pbr · hts_avls(억원) · w52_hgpr …}
받아 오기: 종목마다 한 번 (동시 요청은 helpers 의 세마포어가 줄 세운다). 시가총액은 원 단위로.
"""
import asyncio
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteData, EquityQuoteQueryParams
from MarketPulsePlatform.providers.models.kis.utils.helpers import PRICE, kis_env, kis_get, quote_row, require_rows, split_codes


class KisEquityQuoteQueryParams(EquityQuoteQueryParams):
    """Kis EquityQuote Query."""

    __json_schema_extra__ = {"symbol": {"multiple_items_allowed": True}}

    @field_validator("symbol", mode="before")
    @classmethod
    def _codes(cls, v: Any) -> str:
        return ",".join(split_codes(v))


class KisEquityQuoteData(EquityQuoteData):
    """Kis EquityQuote Data."""

    change: Optional[float] = Field(default=None, description="전일 대비 (원)")
    trade_value: Optional[float] = Field(default=None, description="누적 거래대금 (원)")
    previous_close: Optional[float] = Field(default=None, description="전일 종가 (기준가)")
    open: Optional[float] = Field(default=None, description="시가")
    day_high: Optional[float] = Field(default=None, description="고가")
    day_low: Optional[float] = Field(default=None, description="저가")
    year_high: Optional[float] = Field(default=None, description="52주 최고")
    year_low: Optional[float] = Field(default=None, description="52주 최저")
    market_cap: Optional[float] = Field(default=None, description="시가총액 (원)")
    pe_ratio: Optional[float] = Field(default=None, description="PER")
    pb_ratio: Optional[float] = Field(default=None, description="PBR")
    eps: Optional[float] = Field(default=None, description="EPS")
    bps: Optional[float] = Field(default=None, description="BPS")
    foreign_ratio: Optional[float] = Field(default=None, description="외국인 소진율 (%)")
    sector: Optional[str] = Field(default=None, description="업종")


class KisEquityQuoteFetcher(LocalFetcher[KisEquityQuoteQueryParams, list[KisEquityQuoteData]]):
    """Kis EquityQuote Fetcher."""


    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisEquityQuoteQueryParams:
        return KisEquityQuoteQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KisEquityQuoteQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        appkey, appsecret = require_keys(credentials, "kis", "appkey", "appsecret")
        env = kis_env(credentials)
        path, tr_id = PRICE

        async def one(code: str) -> dict[str, Any]:
            data = await kis_get(path, tr_id, {"fid_cond_mrkt_div_code": "J", "fid_input_iscd": code}, appkey, appsecret, env)
            return quote_row(code, (data or {}).get("output") or {})

        rows = await asyncio.gather(*(one(c) for c in query.symbol.split(",")))
        return require_rows([r for r in rows if r["last_price"]], "현재가")

    @staticmethod
    def transform_data(query: KisEquityQuoteQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KisEquityQuoteData]:
        return [KisEquityQuoteData.model_validate(d) for d in data]
