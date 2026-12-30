"""미 재무부 현금 잔액 (TGA) — 일별 재무부 보고서(DTS)의 마감 잔액. 표준 모델 Series 의 treasury 구현.

공식 문서: https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/operating-cash-balance
  요청: GET /dts/operating_cash_balance?fields=…&filter=record_date:gte:…&page[size]=10000
  응답: {data: [{record_date, account_type, open_today_bal, close_today_bal}], meta: {total-count}} — 백만 달러, 빈 값은 'null'
받아 오기: 이름이 두 번 바뀐 마감 잔액 계정을 하나로 잇고 달러로 바꾼다
"""
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.series import split_known
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams
from MarketPulsePlatform.providers.models.treasury.utils.helpers import FISCAL_URL, SERIES, cash_params, cash_rows, full_page

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 1


class TreasurySeriesQueryParams(SeriesQueryParams):
    """TREASURY Series Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(SERIES)}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — TGA")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_known(v, SERIES))


class TreasurySeriesData(SeriesData):
    """TREASURY Series Data."""


class TreasurySeriesFetcher(ApiFetcher[TreasurySeriesQueryParams, list[TreasurySeriesData]]):
    """TREASURY Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> TreasurySeriesQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        if values.get("start_date") in (None, ""):
            values["start_date"] = date.today() - timedelta(days=365 * DEFAULT_YEARS)
        return TreasurySeriesQueryParams(**values)

    @staticmethod
    async def aextract_data(query: TreasurySeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        params = cash_params(query.start_date, query.end_date or date.today())
        return cash_rows(full_page(await http.amake_json_request(f"{FISCAL_URL}/dts/operating_cash_balance", params=params, timeout=60)))

    @staticmethod
    def transform_data(query: TreasurySeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[TreasurySeriesData]:
        return [TreasurySeriesData.model_validate(d) for d in data]
