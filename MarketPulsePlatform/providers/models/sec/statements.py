"""SEC 재무제표 — EDGAR companyfacts(XBRL) 를 손익 · 재무상태 · 현금흐름으로 (세로형). 표준 모델 IncomeStatement · BalanceSheet · CashFlow · Financials 의 sec 구현.

공식 문서: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
  요청: GET https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json (티커 → CIK 는 company_tickers.json), 키 없음 · User-Agent 필수
  응답: facts["us-gaap"][태그]["units"][단위] = [{start?, end, val, fy, fp, form, filed}, …]. 없는 회사는 404
받아 오기: 계정마다 태그 후보 중 값이 있는 첫 태그 · 연간/분기 기간 고르기 · 분기 현금흐름은 누적 값의 차이 · 잉여현금흐름 계산 (utils/helpers.statement_rows) ·
          Financials 는 재무비율(statement=ratios)까지 (core/common/ratios)
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common.ratios import ratio_rows
from MarketPulsePlatform.core.standard_models.balance_sheet import BalanceSheetData, BalanceSheetQueryParams
from MarketPulsePlatform.core.standard_models.cash_flow import CashFlowData, CashFlowQueryParams
from MarketPulsePlatform.core.standard_models.financials import FinancialsData, FinancialsQueryParams
from MarketPulsePlatform.core.standard_models.income_statement import IncomeStatementData, IncomeStatementQueryParams
from MarketPulsePlatform.providers.models.sec.utils.helpers import (
    STATEMENT_CHOICES, company_facts, normalize_symbol, require_rows, statement_rows,
)


class SecIncomeStatementQueryParams(IncomeStatementQueryParams):
    """SEC IncomeStatement Query."""

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")


class SecIncomeStatementData(IncomeStatementData):
    """SEC IncomeStatement Data."""

    concept: Optional[str] = Field(default=None, description="XBRL us-gaap 태그 (계산 계정은 derived)")
    unit: Optional[str] = Field(default=None, description="단위 (USD · USD/shares · shares)")
    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    form: Optional[str] = Field(default=None, description="처음 보고한 양식 (10-K · 10-Q)")
    filed: Optional[str] = Field(default=None, description="값을 낸 공시의 제출일 (정정이 있으면 마지막)")


class SecIncomeStatementFetcher(ApiFetcher[SecIncomeStatementQueryParams, list[SecIncomeStatementData]]):
    """SEC IncomeStatement Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SecIncomeStatementQueryParams:
        return SecIncomeStatementQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SecIncomeStatementQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = normalize_symbol(query.symbol)
        facts = await company_facts(symbol)
        return require_rows(statement_rows(facts, symbol, "income", query.period, query.limit), symbol, "손익계산서")

    @staticmethod
    def transform_data(query: SecIncomeStatementQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[SecIncomeStatementData]:
        return [SecIncomeStatementData.model_validate(d) for d in data]


class SecBalanceSheetQueryParams(BalanceSheetQueryParams):
    """SEC BalanceSheet Query."""

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")


class SecBalanceSheetData(BalanceSheetData):
    """SEC BalanceSheet Data."""

    concept: Optional[str] = Field(default=None, description="XBRL us-gaap 태그")
    unit: Optional[str] = Field(default=None, description="단위 (USD)")
    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    form: Optional[str] = Field(default=None, description="처음 보고한 양식 (10-K · 10-Q)")
    filed: Optional[str] = Field(default=None, description="값을 낸 공시의 제출일 (정정이 있으면 마지막)")


class SecBalanceSheetFetcher(ApiFetcher[SecBalanceSheetQueryParams, list[SecBalanceSheetData]]):
    """SEC BalanceSheet Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SecBalanceSheetQueryParams:
        return SecBalanceSheetQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SecBalanceSheetQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = normalize_symbol(query.symbol)
        facts = await company_facts(symbol)
        return require_rows(statement_rows(facts, symbol, "balance", query.period, query.limit), symbol, "재무상태표")

    @staticmethod
    def transform_data(query: SecBalanceSheetQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[SecBalanceSheetData]:
        return [SecBalanceSheetData.model_validate(d) for d in data]


class SecCashFlowQueryParams(CashFlowQueryParams):
    """SEC CashFlow Query."""

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")


class SecCashFlowData(CashFlowData):
    """SEC CashFlow Data."""

    concept: Optional[str] = Field(default=None, description="XBRL us-gaap 태그 (계산 계정은 derived)")
    unit: Optional[str] = Field(default=None, description="단위 (USD)")
    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    form: Optional[str] = Field(default=None, description="처음 보고한 양식 (10-K · 10-Q)")
    filed: Optional[str] = Field(default=None, description="값을 낸 공시의 제출일 (정정이 있으면 마지막)")


class SecCashFlowFetcher(ApiFetcher[SecCashFlowQueryParams, list[SecCashFlowData]]):
    """SEC CashFlow Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SecCashFlowQueryParams:
        return SecCashFlowQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SecCashFlowQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = normalize_symbol(query.symbol)
        facts = await company_facts(symbol)
        return require_rows(statement_rows(facts, symbol, "cash_flow", query.period, query.limit), symbol, "현금흐름표")

    @staticmethod
    def transform_data(query: SecCashFlowQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[SecCashFlowData]:
        return [SecCashFlowData.model_validate(d) for d in data]


class SecFinancialsQueryParams(FinancialsQueryParams):
    """SEC Financials Query."""

    period: Literal["annual", "quarter"] = Field(default="annual", description="주기 (annual 연간 · quarter 분기)")


class SecFinancialsData(FinancialsData):
    """SEC Financials Data."""

    concept: Optional[str] = Field(default=None, description="XBRL us-gaap 태그 (계산 계정은 derived)")
    unit: Optional[str] = Field(default=None, description="단위 (USD · USD/shares · shares)")
    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 … Q4)")
    form: Optional[str] = Field(default=None, description="처음 보고한 양식 (10-K · 10-Q)")
    filed: Optional[str] = Field(default=None, description="값을 낸 공시의 제출일 (정정이 있으면 마지막)")


class SecFinancialsFetcher(ApiFetcher[SecFinancialsQueryParams, list[SecFinancialsData]]):
    """SEC Financials Fetcher — companyfacts 한 번으로 세 재무제표."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SecFinancialsQueryParams:
        return SecFinancialsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SecFinancialsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = normalize_symbol(query.symbol)
        facts = await company_facts(symbol)
        rows = [r for s in STATEMENT_CHOICES for r in statement_rows(facts, symbol, s, query.period, query.limit, with_statement=True)]
        return require_rows(rows + ratio_rows(rows, query.period), symbol, "재무제표")

    @staticmethod
    def transform_data(query: SecFinancialsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[SecFinancialsData]:
        return [SecFinancialsData.model_validate(d) for d in data]
