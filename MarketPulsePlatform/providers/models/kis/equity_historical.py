"""KIS 국내주식 기간별 시세 — 일 · 주 · 월봉 (수정주가 기본). 표준 모델 EquityHistorical 의 kis 구현.

사용자 PC 의 exe 에서 도는 LocalFetcher — KIS 키는 그 PC 의 키 저장소(worker/keys.py)에만 있다. 운영 서버에는 KIS 키를 두지 않는다.

공식 문서: https://apiportal.koreainvestment.com — 국내주식 기본시세 · 국내주식기간별시세(일/주/월/년)
  요청: GET /uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice (FHKST03010100)
        FID_INPUT_DATE_1 · 2 (YYYYMMDD) · FID_PERIOD_DIV_CODE (D · W · M) · FID_ORG_ADJ_PRC (0 수정 · 1 원주가)
  응답: output1(종목 정보) · output2[{stck_bsop_date · stck_oprc · stck_hgpr · stck_lwpr · stck_clpr · acml_vol · acml_tr_pbmn}] 최신부터 100개
받아 오기: 100봉씩 끝 날짜를 당겨 이어 받고(helpers.chart) 오래된 것부터 낸다. 기간을 비우면 일봉 1년 · 주봉 5년 · 월봉 10년.
"""
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData, EquityHistoricalQueryParams
from MarketPulsePlatform.providers.models.kis.utils.helpers import chart, kis_env, require_rows, split_codes

#: interval → 기간을 비웠을 때 몇 일 전부터
DEFAULT_DAYS = {"1d": 365, "1wk": 5 * 365, "1mo": 10 * 365}


class KisEquityHistoricalQueryParams(EquityHistoricalQueryParams):
    """Kis EquityHistorical Query."""

    symbol: str = Field(description="국내 종목 코드 6자리 (예: 005930)")
    adjusted: bool = Field(default=True, description="수정주가 (액면분할 · 증자 반영)")

    @field_validator("symbol", mode="before")
    @classmethod
    def _code(cls, v: Any) -> str:
        return split_codes(v)[0]


class KisEquityHistoricalData(EquityHistoricalData):
    """Kis EquityHistorical Data."""

    trade_value: Optional[float] = Field(default=None, description="거래대금 (원)")


class KisEquityHistoricalFetcher(LocalFetcher[KisEquityHistoricalQueryParams, list[KisEquityHistoricalData]]):
    """Kis EquityHistorical Fetcher."""


    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisEquityHistoricalQueryParams:
        query = KisEquityHistoricalQueryParams(**params)
        end = query.end_date or date.today()
        start = query.start_date or end - timedelta(days=DEFAULT_DAYS[query.interval])
        return query.model_copy(update={"start_date": start, "end_date": end})

    @staticmethod
    async def aextract_data(query: KisEquityHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        appkey, appsecret = require_keys(credentials, "kis", "appkey", "appsecret")
        rows, _ = await chart(query.symbol, query.start_date, query.end_date, query.interval, appkey, appsecret,
                              kis_env(credentials), adjusted=query.adjusted)
        return require_rows(rows, f"{query.symbol} 시세")

    @staticmethod
    def transform_data(query: KisEquityHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KisEquityHistoricalData]:
        return [KisEquityHistoricalData.model_validate(d) for d in data]
