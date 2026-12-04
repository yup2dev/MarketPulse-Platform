"""KOSIS 통계표 시계열 (범용) — 표준 모델 Series 의 kosis 구현. 통계표 · 항목 · 분류 코드를 symbol 로 받는다.

공식 문서: https://kosis.kr/openapi/devGuide/devGuide_0201List.do
  요청: statisticsParameterData.do?method=getList&orgId&tblId&itmId&objL1..3&prdSe&startPrdDe&endPrdDe
  응답: [{"PRD_DE", "DT", "ITM_ID", "ITM_NM", "C1", "C1_NM", "C2", "C2_NM", "UNIT_NM", "TBL_NM", "LST_CHN_DE", …}]
        오류는 {"err": "30", "errMsg": …}

symbol = 기관/통계표[/항목[/분류1[/분류2]]] (예: 101/DT_1J22003/T/0). 빠진 코드는 전부(ALL) — 한 symbol 이 여러 계열을 낼 수 있다.
응답 행의 symbol 은 실제 코드로 채운 같은 표기 (101/DT_1J22003 → 101/DT_1J22003/T/0 · 101/DT_1J22003/T/1 …).
받아 오기: symbol 마다 요청 한 번 → 세로형 행 (요청 순서대로), metadata = {요청 symbol: 통계표 정보}.
"""
import asyncio
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher, Data, MetaResult, QueryParams
from MarketPulsePlatform.core.common import add_warning
from MarketPulsePlatform.providers.models.kosis.utils.helpers import (
    PRD_SE_CHOICES, TableQuery, check_prd_se, default_range, fetch_rows, parse_symbol, row_name, row_symbol, split_symbols,
    to_series_rows,
)
from MarketPulsePlatform.core.standard_models.series import SeriesData, SeriesQueryParams


class KosisPeriodParams(QueryParams):
    """KOSIS 수록주기 — 지표 QueryParams 가 같이 상속한다."""

    __json_schema_extra__ = {"prd_se": {"choices": PRD_SE_CHOICES}}

    prd_se: str = Field(default="M", description="수록주기 (M 월, Q 분기, Y 연)")


class KosisCellData(Data):
    """KOSIS 통계표 한 칸의 고유 칸 — 지표 Data 가 같이 상속한다."""

    item_id: Optional[str] = Field(default=None, description="항목 ID")
    item_name: Optional[str] = Field(default=None, description="항목명")
    category_id: Optional[str] = Field(default=None, description="분류 코드")
    category_name: Optional[str] = Field(default=None, description="분류 이름")


class KosisSeriesQueryParams(SeriesQueryParams, KosisPeriodParams):
    """KOSIS Series Query — symbol 에 통계표 코드를 '/' 로 잇는다."""

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        """'101/DT_1J22003/T/0, 101/DT_1J22004' 꼴 검사 → 공백 없이 쉼표로."""
        return ",".join(split_symbols(v))

    @field_validator("prd_se", mode="before")
    @classmethod
    def _prd_se(cls, v: Any) -> str:
        return check_prd_se(v)


class KosisSeriesData(SeriesData, KosisCellData):
    """KOSIS Series Data — 통계표 한 칸 (시점 × 항목 × 분류)."""

    category2_id: Optional[str] = Field(default=None, description="분류2 코드")
    category2_name: Optional[str] = Field(default=None, description="분류2 이름")


class KosisSeriesFetcher(ApiFetcher[KosisSeriesQueryParams, list[KosisSeriesData]]):
    """KOSIS Series Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KosisSeriesQueryParams:
        return KosisSeriesQueryParams(**default_range(params))

    @staticmethod
    async def aextract_data(query: KosisSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        symbols = query.symbol.split(",")

        async def one(symbol: str) -> tuple[dict[str, str], list[dict[str, Any]], dict[str, Any]]:
            codes = parse_symbol(symbol)
            request = TableQuery(prd_se=query.prd_se, start_date=query.start_date, end_date=query.end_date, **codes)
            rows, metadata = to_series_rows(request, await fetch_rows(request, credentials))
            return codes, rows, metadata

        out: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {}
        for symbol, (codes, rows, meta) in zip(symbols, await asyncio.gather(*(one(s) for s in symbols))):
            if not rows and len(symbols) > 1:
                add_warning(f"{symbol}: 데이터 없음")
            out.extend({**row, "symbol": row_symbol(codes, row), "name": row_name(row)} for row in rows)
            metadata[symbol] = meta
        return {"rows": out, "metadata": metadata}

    @staticmethod
    def transform_data(query: KosisSeriesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[KosisSeriesData]]:
        return MetaResult(result=[KosisSeriesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
