"""FMP 재무제표 — /income-statement · /balance-sheet-statement · /cash-flow-statement (숫자 칸을 계정으로, 세로형).

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
import asyncio
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.income_statement import IncomeStatementData, IncomeStatementQueryParams
from MarketPulsePlatform.core.standard_models.balance_sheet import BalanceSheetData, BalanceSheetQueryParams
from MarketPulsePlatform.core.standard_models.cash_flow import CashFlowData, CashFlowQueryParams
from MarketPulsePlatform.core.standard_models.financials import FinancialsData, FinancialsQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import STATEMENT_PATHS, check, statement_rows, url


class FmpIncomeStatementQueryParams(IncomeStatementQueryParams):
    """FMP IncomeStatement Query."""


class FmpIncomeStatementData(IncomeStatementData):
    """FMP IncomeStatement Data."""

    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 …)")
    currency: Optional[str] = Field(default=None, description="보고 통화")


class FmpIncomeStatementFetcher(ApiFetcher[FmpIncomeStatementQueryParams, list[FmpIncomeStatementData]]):
    """FMP IncomeStatement Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpIncomeStatementQueryParams:
        return FmpIncomeStatementQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpIncomeStatementQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(STATEMENT_PATHS["income"]), timeout=30,
                                             params={"symbol": query.symbol.upper(), "period": query.period, "limit": query.limit, "apikey": key})
        return statement_rows(query.symbol.upper(), check(body))

    @staticmethod
    def transform_data(query: FmpIncomeStatementQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpIncomeStatementData]:
        return [FmpIncomeStatementData.model_validate(d) for d in data]


class FmpBalanceSheetQueryParams(BalanceSheetQueryParams):
    """FMP BalanceSheet Query."""


class FmpBalanceSheetData(BalanceSheetData):
    """FMP BalanceSheet Data."""

    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 …)")
    currency: Optional[str] = Field(default=None, description="보고 통화")


class FmpBalanceSheetFetcher(ApiFetcher[FmpBalanceSheetQueryParams, list[FmpBalanceSheetData]]):
    """FMP BalanceSheet Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpBalanceSheetQueryParams:
        return FmpBalanceSheetQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpBalanceSheetQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(STATEMENT_PATHS["balance"]), timeout=30,
                                             params={"symbol": query.symbol.upper(), "period": query.period, "limit": query.limit, "apikey": key})
        return statement_rows(query.symbol.upper(), check(body))

    @staticmethod
    def transform_data(query: FmpBalanceSheetQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpBalanceSheetData]:
        return [FmpBalanceSheetData.model_validate(d) for d in data]


class FmpCashFlowQueryParams(CashFlowQueryParams):
    """FMP CashFlow Query."""


class FmpCashFlowData(CashFlowData):
    """FMP CashFlow Data."""

    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 …)")
    currency: Optional[str] = Field(default=None, description="보고 통화")


class FmpCashFlowFetcher(ApiFetcher[FmpCashFlowQueryParams, list[FmpCashFlowData]]):
    """FMP CashFlow Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpCashFlowQueryParams:
        return FmpCashFlowQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpCashFlowQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        body = await http.amake_json_request(url(STATEMENT_PATHS["cash_flow"]), timeout=30,
                                             params={"symbol": query.symbol.upper(), "period": query.period, "limit": query.limit, "apikey": key})
        return statement_rows(query.symbol.upper(), check(body))

    @staticmethod
    def transform_data(query: FmpCashFlowQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpCashFlowData]:
        return [FmpCashFlowData.model_validate(d) for d in data]


class FmpFinancialsQueryParams(FinancialsQueryParams):
    """FMP Financials Query."""


class FmpFinancialsData(FinancialsData):
    """FMP Financials Data."""

    fiscal_year: Optional[str] = Field(default=None, description="회계 연도")
    fiscal_period: Optional[str] = Field(default=None, description="회계 기간 (FY · Q1 …)")
    currency: Optional[str] = Field(default=None, description="보고 통화")


class FmpFinancialsFetcher(ApiFetcher[FmpFinancialsQueryParams, list[FmpFinancialsData]]):
    """FMP Financials Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpFinancialsQueryParams:
        return FmpFinancialsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpFinancialsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        params = {"symbol": query.symbol.upper(), "period": query.period, "limit": query.limit, "apikey": key}
        names = list(STATEMENT_PATHS)
        bodies = await asyncio.gather(*(http.amake_json_request(url(STATEMENT_PATHS[n]), params=params, timeout=30) for n in names))
        return [row for n, body in zip(names, bodies) for row in statement_rows(query.symbol.upper(), check(body), n)]

    @staticmethod
    def transform_data(query: FmpFinancialsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpFinancialsData]:
        return [FmpFinancialsData.model_validate(d) for d in data]
