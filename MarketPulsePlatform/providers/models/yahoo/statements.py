"""Yahoo 재무제표 — income_stmt · balance_sheet · cashflow (분기는 quarterly_…), 세로형으로 편다.

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.income_statement import IncomeStatementData, IncomeStatementQueryParams
from MarketPulsePlatform.core.standard_models.balance_sheet import BalanceSheetData, BalanceSheetQueryParams
from MarketPulsePlatform.core.standard_models.cash_flow import CashFlowData, CashFlowQueryParams
from MarketPulsePlatform.core.standard_models.financials import FinancialsData, FinancialsQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import STATEMENTS, statement_rows


class YahooIncomeStatementQueryParams(IncomeStatementQueryParams):
    """Yahoo IncomeStatement Query."""


class YahooIncomeStatementData(IncomeStatementData):
    """Yahoo IncomeStatement Data."""


class YahooIncomeStatementFetcher(LocalFetcher[YahooIncomeStatementQueryParams, list[YahooIncomeStatementData]]):
    """Yahoo IncomeStatement Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooIncomeStatementQueryParams:
        return YahooIncomeStatementQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooIncomeStatementQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return statement_rows(query.symbol.upper(), getattr(t, STATEMENTS["income"][query.period == "quarter"]), query.limit)

    @staticmethod
    def transform_data(query: YahooIncomeStatementQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooIncomeStatementData]:
        return [YahooIncomeStatementData.model_validate(d) for d in data]


class YahooBalanceSheetQueryParams(BalanceSheetQueryParams):
    """Yahoo BalanceSheet Query."""


class YahooBalanceSheetData(BalanceSheetData):
    """Yahoo BalanceSheet Data."""


class YahooBalanceSheetFetcher(LocalFetcher[YahooBalanceSheetQueryParams, list[YahooBalanceSheetData]]):
    """Yahoo BalanceSheet Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooBalanceSheetQueryParams:
        return YahooBalanceSheetQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooBalanceSheetQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return statement_rows(query.symbol.upper(), getattr(t, STATEMENTS["balance"][query.period == "quarter"]), query.limit)

    @staticmethod
    def transform_data(query: YahooBalanceSheetQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooBalanceSheetData]:
        return [YahooBalanceSheetData.model_validate(d) for d in data]


class YahooCashFlowQueryParams(CashFlowQueryParams):
    """Yahoo CashFlow Query."""


class YahooCashFlowData(CashFlowData):
    """Yahoo CashFlow Data."""


class YahooCashFlowFetcher(LocalFetcher[YahooCashFlowQueryParams, list[YahooCashFlowData]]):
    """Yahoo CashFlow Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooCashFlowQueryParams:
        return YahooCashFlowQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooCashFlowQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return statement_rows(query.symbol.upper(), getattr(t, STATEMENTS["cash_flow"][query.period == "quarter"]), query.limit)

    @staticmethod
    def transform_data(query: YahooCashFlowQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooCashFlowData]:
        return [YahooCashFlowData.model_validate(d) for d in data]


class YahooFinancialsQueryParams(FinancialsQueryParams):
    """Yahoo Financials Query."""


class YahooFinancialsData(FinancialsData):
    """Yahoo Financials Data."""


class YahooFinancialsFetcher(LocalFetcher[YahooFinancialsQueryParams, list[YahooFinancialsData]]):
    """Yahoo Financials Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooFinancialsQueryParams:
        return YahooFinancialsQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooFinancialsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        t = yf.Ticker(query.symbol.upper())
        return [row for name, attrs in STATEMENTS.items()
                for row in statement_rows(query.symbol.upper(), getattr(t, attrs[query.period == "quarter"]), query.limit, name)]

    @staticmethod
    def transform_data(query: YahooFinancialsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooFinancialsData]:
        return [YahooFinancialsData.model_validate(d) for d in data]
