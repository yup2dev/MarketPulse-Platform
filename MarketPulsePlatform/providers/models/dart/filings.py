"""DART 공시 목록 — 금융감독원 전자공시 OpenDART 공시검색. 표준 모델 CompanyFilings 의 dart 구현.

공식 문서: https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019001
  요청: GET /api/list.json (crtfc_key · corp_code · bgn_de · end_de · pblntf_ty · page_no · page_count≤100)
  응답: {status, total_page, list: [{report_nm, rcept_no, flr_nm, rcept_dt, rm, …}]}, 오류는 status 코드
받아 오기: 종목 코드 → 고유번호, 기간(기본 1년) · 유형별로 쪽을 넘겨 모으기 · 최근 순 · 서식 이름(report_nm 앞뒤 꼬리표 뗀 것) ·
          원문 링크 (utils/helpers.fetch_filings · filing_row)
"""
from datetime import date, timedelta
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.company_filings import CompanyFilingsData, CompanyFilingsQueryParams
from MarketPulsePlatform.providers.models.dart.utils.helpers import (
    FILING_TYPE_CHOICES, corp_for, fetch_filings, filing_row, filing_types, normalize_symbol, require_rows,
)

DEFAULT_DAYS = 365


class DartCompanyFilingsQueryParams(CompanyFilingsQueryParams):
    """DART CompanyFilings Query."""

    __json_schema_extra__ = {"form_type": {"choices": FILING_TYPE_CHOICES, "multiple_items_allowed": True}}

    form_type: Optional[str] = Field(
        default=None,
        description="공시 유형 (쉼표로 여러 개) — A 정기 · B 주요사항 · C 발행 · D 지분 · E 기타 · F 외부감사 · I 거래소 · J 공정위. "
                    "비우거나 다른 값(10-K 같은 SEC 서식)이면 지분공시(D) · G · H · J 를 뺀 나머지",
    )
    start_date: Optional[date] = Field(default=None, description="시작일 (기본 1년 전)")
    end_date: Optional[date] = Field(default=None, description="종료일 (기본 오늘)")


class DartCompanyFilingsData(CompanyFilingsData):
    """DART CompanyFilings Data."""

    rcept_no: Optional[str] = Field(default=None, description="접수번호")
    filer: Optional[str] = Field(default=None, description="공시 제출인")
    remark: Optional[str] = Field(default=None, description="비고 (유 = 유가증권 · 코 = 코스닥 · 정 = 정정 …)")
    periodic: bool = Field(default=False, description="정기 보고서(사업 · 반기 · 분기보고서)인가")
    corp_name: Optional[str] = Field(default=None, description="회사명")


class DartCompanyFilingsFetcher(ApiFetcher[DartCompanyFilingsQueryParams, list[DartCompanyFilingsData]]):
    """DART CompanyFilings Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DartCompanyFilingsQueryParams:
        query = DartCompanyFilingsQueryParams(**params)
        query.end_date = query.end_date or date.today()
        query.start_date = query.start_date or query.end_date - timedelta(days=DEFAULT_DAYS)
        return query

    @staticmethod
    async def aextract_data(query: DartCompanyFilingsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "dart")
        symbol = normalize_symbol(query.symbol)
        corp_code, _ = await corp_for(symbol, api_key)
        items = await fetch_filings(corp_code, api_key, query.start_date, query.end_date, filing_types(query.form_type), query.limit)
        return require_rows([r for r in (filing_row(i, symbol) for i in items) if r], symbol, "공시")

    @staticmethod
    def transform_data(query: DartCompanyFilingsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DartCompanyFilingsData]:
        return [DartCompanyFilingsData.model_validate(d) for d in data]
