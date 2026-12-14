"""KIS 종목 위험 지표 — 베타 · 상관 · 알파 · 변동성 · 샤프 · 최대 낙폭 (KOSPI · KOSDAQ · KOSPI200 대비). 표준 모델 StockRisk 의 kis 구현.

사용자 PC 의 exe 에서 도는 LocalFetcher — KIS 키는 그 PC 의 키 저장소(worker/keys.py)에만 있다. 운영 서버에는 KIS 키를 두지 않는다.

공식 문서: https://apiportal.koreainvestment.com
  종목 일봉: GET /uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice (FHKST03010100, 수정주가)
  지수 일봉: GET /uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice (FHKUP03500100) FID_INPUT_ISCD 0001 · 1001 · 2001
받아 오기: 벤치마크 일봉 한 번 + 종목마다 일봉 → core.common.risk.risk_metrics (같은 날짜끼리 맞춰 계산). 기간을 비우면 1년.
"""
import asyncio
from datetime import date, timedelta
from typing import Any, Literal, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.core.common.risk import risk_metrics
from MarketPulsePlatform.core.standard_models.stock_risk import StockRiskData, StockRiskQueryParams
from MarketPulsePlatform.providers.models.kis.utils.helpers import (
    INDEX_CODE, INDEX_NAME, chart, kis_env, require_rows, split_codes,
)

#: 종목을 최대 몇 개까지 한 번에
MAX_SYMBOLS = 20


class KisStockRiskQueryParams(StockRiskQueryParams):
    """Kis StockRisk Query."""

    __json_schema_extra__ = {"symbol": {"multiple_items_allowed": True}, "benchmark": {"choices": list(INDEX_CODE)}}

    benchmark: Literal["kospi", "kosdaq", "kospi200"] = Field(default="kospi", description="벤치마크 지수")

    @field_validator("symbol", mode="before")
    @classmethod
    def _codes(cls, v: Any) -> str:
        codes = split_codes(v)
        if len(codes) > MAX_SYMBOLS:
            raise ValueError(f"종목은 {MAX_SYMBOLS}개까지입니다")
        return ",".join(codes)


class KisStockRiskData(StockRiskData):
    """Kis StockRisk Data."""


class KisStockRiskFetcher(LocalFetcher[KisStockRiskQueryParams, list[KisStockRiskData]]):
    """Kis StockRisk Fetcher."""


    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisStockRiskQueryParams:
        query = KisStockRiskQueryParams(**params)
        end = query.end_date or date.today()
        return query.model_copy(update={"start_date": query.start_date or end - timedelta(days=365), "end_date": end})

    @staticmethod
    async def aextract_data(query: KisStockRiskQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        appkey, appsecret = require_keys(credentials, "kis", "appkey", "appsecret")
        env = kis_env(credentials)
        start, end = query.start_date, query.end_date
        bench_rows, _ = await chart(INDEX_CODE[query.benchmark], start, end, "1d", appkey, appsecret, env, index=True)
        bench = {r["date"]: r["close"] for r in bench_rows if r["close"]}

        async def one(code: str) -> Optional[dict[str, Any]]:
            bars, info = await chart(code, start, end, "1d", appkey, appsecret, env)
            closes = {r["date"]: r["close"] for r in bars if r["close"]}
            if len(closes) < 2:
                return None
            days = sorted(closes)
            return {"symbol": code, "name": info.get("hts_kor_isnm") or None, "benchmark": INDEX_NAME[query.benchmark],
                    "start_date": days[0], "end_date": days[-1], "last_close": closes[days[-1]],
                    **risk_metrics(closes, bench, query.risk_free)}

        rows = await asyncio.gather(*(one(c) for c in query.symbol.split(",")))
        return require_rows([r for r in rows if r], "위험 지표")

    @staticmethod
    def transform_data(query: KisStockRiskQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KisStockRiskData]:
        return [KisStockRiskData.model_validate(d) for d in data]
