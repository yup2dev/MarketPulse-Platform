"""ECOS 통계표 시계열 (StatisticSearch) — 한국은행 경제통계시스템. 표준 모델 Series 의 ecos 구현.

공식 문서: https://ecos.bok.or.kr/api/#/DevGuide/DevSpeciflcation
  요청: /StatisticSearch/{키}/json/kr/{시작}/{끝}/{통계표}/{주기}/{시작기간}/{끝기간}/{항목1}[/{항목2}/{항목3}]
  응답: {"StatisticSearch": {"row": [{"TIME", "DATA_VALUE", "ITEM_NAME1", "UNIT_NAME", "STAT_NAME", …}]}}
        오류는 {"RESULT": {"CODE": "INFO-200", "MESSAGE": …}}

symbol = 통계표/항목1[/항목2/항목3] (예: 722Y001/0101000 기준금리, 901Y009/0 소비자물가지수). 쉼표로 여러 계열 — 계열마다 요청 한 번.
받아 오기: 원본 행에 symbol · name(항목명 1~3) 을 붙여 요청 순서대로 잇는다. 데이터 없는 계열은 경고로.
"""
import asyncio
from datetime import date
from typing import Any, Literal, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import add_warning, require_key
from MarketPulsePlatform.providers.models.ecos.utils.helpers import (
    CYCLE_CHOICES, build_url, item_name, parse_period, response_rows, split_symbols, to_float, years_ago,
)
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams

#: 기간을 안 주면 최근 몇 년
DEFAULT_YEARS = 10


class EcosSeriesQueryParams(SeriesQueryParams):
    """ECOS Series Query."""

    __json_schema_extra__ = {"cycle": {"choices": CYCLE_CHOICES}}

    cycle: Literal["D", "M", "Q", "A"] = Field(default="M", description="주기 (D 일, M 월, Q 분기, A 연)")
    limit: int = Field(default=10000, ge=1, description="계열마다 최대 행 수")

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        """'722Y001/0101000, 901Y009/0' 꼴 검사 → 공백 없이 쉼표로."""
        return ",".join(split_symbols(v))


class EcosSeriesData(SeriesData):
    """ECOS Series Data — symbol = 통계표/항목, name = 항목명."""

    __alias_dict__ = {"date": "TIME", "value": "DATA_VALUE", "unit": "UNIT_NAME", "stat_name": "STAT_NAME"}

    stat_name: Optional[str] = Field(default=None, description="통계표명")

    @field_validator("date", mode="before")
    @classmethod
    def _period(cls, v: Any) -> Optional[date]:
        """202401 · 2024Q1 · 2024 · 20240105 → 기간 첫날."""
        return parse_period(v)

    @field_validator("value", mode="before")
    @classmethod
    def _number(cls, v: Any) -> Optional[float]:
        """'1,234.5' → 1234.5."""
        return to_float(v)


class EcosSeriesFetcher(ApiFetcher[EcosSeriesQueryParams, list[EcosSeriesData]]):
    """ECOS Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> EcosSeriesQueryParams:
        """기간을 안 주면 최근 DEFAULT_YEARS 년."""
        values = dict(params)
        today = date.today()
        if values.get("start_date") in (None, ""):
            values["start_date"] = years_ago(today, DEFAULT_YEARS)
        if values.get("end_date") in (None, ""):
            values["end_date"] = today
        return EcosSeriesQueryParams(**values)

    @staticmethod
    async def aextract_data(query: EcosSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "ecos")
        symbols = query.symbol.split(",")
        responses = await asyncio.gather(*(http.amake_json_request(build_url(query, s, api_key), timeout=20) for s in symbols))
        out: list[dict[str, Any]] = []
        for symbol, response in zip(symbols, responses):
            rows = response_rows(response)
            if not rows and len(symbols) > 1:
                add_warning(f"{symbol}: 데이터 없음")
            out.extend({**row, "symbol": symbol, "name": item_name(row)} for row in rows)
        return out

    @staticmethod
    def transform_data(query: EcosSeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[EcosSeriesData]:
        return [EcosSeriesData.model_validate(d) for d in data]
