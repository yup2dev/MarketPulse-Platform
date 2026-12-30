"""대만 상장사 월 매출 — 증권거래소에 내는 월 보고를 FinMind 가 모은 것 (대만달러). 표준 모델 Series 의 finmind 구현.

공식 문서: https://finmind.github.io/tutor/TaiwanMarket/Fundamental/#taiwanstockmonthrevenue
  요청: GET /api/v4/data?dataset=TaiwanStockMonthRevenue&data_id=2330&start_date=2024-01-01 — 종목마다 한 번
  응답: {status, msg, data: [{date(발표 달), revenue, revenue_year, revenue_month}, …]}
받아 오기: 매출이 난 달 첫날로 맞춰 요청한 종목 순서대로 잇는다. 데이터 없는 종목은 경고로.
"""
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import add_warning
from MarketPulsePlatform.core.common.series import in_range
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.finmind.utils.helpers import DATA_URL, DATASET, revenue_rows, split_symbols

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 5


class FinmindMonthlyRevenueQueryParams(SeriesQueryParams):
    """FINMIND MonthlyRevenue Query."""

    symbol: str = Field(description="대만 종목 번호 (쉼표로 여러 개) — 2330 TSMC · 2317 폭스콘")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_symbols(v))


class FinmindMonthlyRevenueData(SeriesData):
    """FINMIND MonthlyRevenue Data."""


class FinmindMonthlyRevenueFetcher(ApiFetcher[FinmindMonthlyRevenueQueryParams, list[FinmindMonthlyRevenueData]]):
    """FINMIND MonthlyRevenue Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FinmindMonthlyRevenueQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=365 * DEFAULT_YEARS)
        return FinmindMonthlyRevenueQueryParams(**values)

    @staticmethod
    async def aextract_data(query: FinmindMonthlyRevenueQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for symbol in query.symbol.split(","):   # 키 없는 공개 API 라 한 번에 하나씩
            params = {"dataset": DATASET, "data_id": symbol, "start_date": query.start_date.isoformat()}
            rows = [r for r in revenue_rows(await http.amake_json_request(DATA_URL, params=params), symbol)
                    if in_range(r["date"], query.start_date, query.end_date)]
            if not rows:
                add_warning(f"{symbol}: 데이터 없음")
            out.extend(rows)
        return out

    @staticmethod
    def transform_data(query: FinmindMonthlyRevenueQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FinmindMonthlyRevenueData]:
        return [FinmindMonthlyRevenueData.model_validate(d) for d in data]
