"""DART 재무제표 — 금융감독원 전자공시 OpenDART 단일회사 전체 재무제표를 손익 · 재무상태 · 현금흐름으로 (세로형).
표준 모델 IncomeStatement · BalanceSheet · CashFlow · Financials 의 dart 구현.

공식 문서: https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS003&apiId=2019020
  요청: GET /api/fnlttSinglAcntAll.json (crtfc_key · corp_code · bsns_year · reprt_code · fs_div) — 종목 코드 → corp_code 는 corpCode.xml
  응답: {status, message, list: [{sj_div, account_id, account_nm, thstrm_amount, thstrm_add_amount, frmtrm_amount, …}]}, 오류는 status 코드
받아 오기: 보고서(연간 = 사업보고서, 분기 = 분 · 반기 · 3분기 · 사업보고서)를 모아 계정 찾기 · 분기 값 만들기 ·
          잉여현금흐름 계산 · 연결이 없으면 별도 (utils/helpers.statement_rows) · Financials 는 재무비율까지 (core/common/ratios)
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.common.ratios import ratio_rows
from MarketPulsePlatform.core.standard_models.balance_sheet import BalanceSheetData, BalanceSheetQueryParams
from MarketPulsePlatform.core.standard_models.cash_flow import CashFlowData, CashFlowQueryParams
from MarketPulsePlatform.core.standard_models.financials import FinancialsData, FinancialsQueryParams
from MarketPulsePlatform.core.standard_models.income_statement import IncomeStatementData, IncomeStatementQueryParams
from MarketPulsePlatform.providers.models.dart.utils.helpers import (
    FS_DIV_CHOICES, STATEMENT_CHOICES, load_reports, normalize_symbol, require_rows, statement_rows,
)


class DartIncomeStatementQueryParams(IncomeStatementQueryParams):
    """DART IncomeStatement Query."""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}, "fs_div": {"choices": FS_DIV_CHOICES}}

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    fs_div: Literal["CFS", "OFS"] = Field(default="CFS", description="CFS 연결 · OFS 별도 (연결이 없는 회사는 별도로 돌려준다)")


class DartIncomeStatementData(IncomeStatementData):
    """DART IncomeStatement Data."""

    account_id: Optional[str] = Field(default=None, description="IFRS · DART 표준 계정 (계산 계정은 derived)")
    account_name: Optional[str] = Field(default=None, description="공시의 계정명")
    unit: Optional[str] = Field(default=None, description="단위 (KRW · KRW/shares)")
    fiscal_year: Optional[str] = Field(default=None, description="사업연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    report: Optional[str] = Field(default=None, description="값을 낸 보고서 (사업보고서 · 반기보고서 …)")
    rcept_no: Optional[str] = Field(default=None, description="공시 접수번호")
    fs_div: Optional[str] = Field(default=None, description="CFS 연결 · OFS 별도")


class DartIncomeStatementFetcher(ApiFetcher[DartIncomeStatementQueryParams, list[DartIncomeStatementData]]):
    """DART IncomeStatement Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DartIncomeStatementQueryParams:
        return DartIncomeStatementQueryParams(**params)

    @staticmethod
    async def aextract_data(query: DartIncomeStatementQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "dart")
        symbol = normalize_symbol(query.symbol)
        reports, fy_month, fs_div = await load_reports(symbol, api_key, query.period, query.limit, query.fs_div)
        return require_rows(statement_rows(reports, symbol, "income", query.period, query.limit, fy_month, fs_div), symbol, "손익계산서")

    @staticmethod
    def transform_data(query: DartIncomeStatementQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DartIncomeStatementData]:
        return [DartIncomeStatementData.model_validate(d) for d in data]


class DartBalanceSheetQueryParams(BalanceSheetQueryParams):
    """DART BalanceSheet Query."""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}, "fs_div": {"choices": FS_DIV_CHOICES}}

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    fs_div: Literal["CFS", "OFS"] = Field(default="CFS", description="CFS 연결 · OFS 별도 (연결이 없는 회사는 별도로 돌려준다)")


class DartBalanceSheetData(BalanceSheetData):
    """DART BalanceSheet Data."""

    account_id: Optional[str] = Field(default=None, description="IFRS · DART 표준 계정")
    account_name: Optional[str] = Field(default=None, description="공시의 계정명")
    unit: Optional[str] = Field(default=None, description="단위 (KRW · KRW/shares)")
    fiscal_year: Optional[str] = Field(default=None, description="사업연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    report: Optional[str] = Field(default=None, description="값을 낸 보고서 (사업보고서 · 반기보고서 …)")
    rcept_no: Optional[str] = Field(default=None, description="공시 접수번호")
    fs_div: Optional[str] = Field(default=None, description="CFS 연결 · OFS 별도")


class DartBalanceSheetFetcher(ApiFetcher[DartBalanceSheetQueryParams, list[DartBalanceSheetData]]):
    """DART BalanceSheet Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DartBalanceSheetQueryParams:
        return DartBalanceSheetQueryParams(**params)

    @staticmethod
    async def aextract_data(query: DartBalanceSheetQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "dart")
        symbol = normalize_symbol(query.symbol)
        reports, fy_month, fs_div = await load_reports(symbol, api_key, query.period, query.limit, query.fs_div)
        return require_rows(statement_rows(reports, symbol, "balance", query.period, query.limit, fy_month, fs_div), symbol, "재무상태표")

    @staticmethod
    def transform_data(query: DartBalanceSheetQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DartBalanceSheetData]:
        return [DartBalanceSheetData.model_validate(d) for d in data]


class DartCashFlowQueryParams(CashFlowQueryParams):
    """DART CashFlow Query."""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}, "fs_div": {"choices": FS_DIV_CHOICES}}

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    fs_div: Literal["CFS", "OFS"] = Field(default="CFS", description="CFS 연결 · OFS 별도 (연결이 없는 회사는 별도로 돌려준다)")


class DartCashFlowData(CashFlowData):
    """DART CashFlow Data."""

    account_id: Optional[str] = Field(default=None, description="IFRS · DART 표준 계정 (계산 계정은 derived)")
    account_name: Optional[str] = Field(default=None, description="공시의 계정명")
    unit: Optional[str] = Field(default=None, description="단위 (KRW · KRW/shares)")
    fiscal_year: Optional[str] = Field(default=None, description="사업연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    report: Optional[str] = Field(default=None, description="값을 낸 보고서 (사업보고서 · 반기보고서 …)")
    rcept_no: Optional[str] = Field(default=None, description="공시 접수번호")
    fs_div: Optional[str] = Field(default=None, description="CFS 연결 · OFS 별도")


class DartCashFlowFetcher(ApiFetcher[DartCashFlowQueryParams, list[DartCashFlowData]]):
    """DART CashFlow Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DartCashFlowQueryParams:
        return DartCashFlowQueryParams(**params)

    @staticmethod
    async def aextract_data(query: DartCashFlowQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "dart")
        symbol = normalize_symbol(query.symbol)
        reports, fy_month, fs_div = await load_reports(symbol, api_key, query.period, query.limit, query.fs_div)
        return require_rows(statement_rows(reports, symbol, "cash_flow", query.period, query.limit, fy_month, fs_div), symbol, "현금흐름표")

    @staticmethod
    def transform_data(query: DartCashFlowQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DartCashFlowData]:
        return [DartCashFlowData.model_validate(d) for d in data]


class DartFinancialsQueryParams(FinancialsQueryParams):
    """DART Financials Query."""

    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}, "fs_div": {"choices": FS_DIV_CHOICES}}

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")
    fs_div: Literal["CFS", "OFS"] = Field(default="CFS", description="CFS 연결 · OFS 별도 (연결이 없는 회사는 별도로 돌려준다)")


class DartFinancialsData(FinancialsData):
    """DART Financials Data."""

    account_id: Optional[str] = Field(default=None, description="IFRS · DART 표준 계정 (계산 계정은 derived)")
    account_name: Optional[str] = Field(default=None, description="공시의 계정명")
    unit: Optional[str] = Field(default=None, description="단위 (KRW · KRW/shares)")
    fiscal_year: Optional[str] = Field(default=None, description="사업연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    report: Optional[str] = Field(default=None, description="값을 낸 보고서 (사업보고서 · 반기보고서 …)")
    rcept_no: Optional[str] = Field(default=None, description="공시 접수번호")
    fs_div: Optional[str] = Field(default=None, description="CFS 연결 · OFS 별도")


class DartFinancialsFetcher(ApiFetcher[DartFinancialsQueryParams, list[DartFinancialsData]]):
    """DART Financials Fetcher — 같은 보고서들로 세 재무제표."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DartFinancialsQueryParams:
        return DartFinancialsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: DartFinancialsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "dart")
        symbol = normalize_symbol(query.symbol)
        reports, fy_month, fs_div = await load_reports(symbol, api_key, query.period, query.limit, query.fs_div)
        rows = [r for s in STATEMENT_CHOICES
                for r in statement_rows(reports, symbol, s, query.period, query.limit, fy_month, fs_div, with_statement=True)]
        return require_rows(rows + ratio_rows(rows, query.period, {"fs_div": fs_div}), symbol, "재무제표")

    @staticmethod
    def transform_data(query: DartFinancialsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DartFinancialsData]:
        return [DartFinancialsData.model_validate(d) for d in data]
