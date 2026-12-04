"""Yahoo 공시 목록 — Ticker.sec_filings (SEC EDGAR 링크).

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.company_filings import CompanyFilingsData, CompanyFilingsQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import filing_rows


class YahooCompanyFilingsQueryParams(CompanyFilingsQueryParams):
    """Yahoo CompanyFilings Query."""


class YahooCompanyFilingsData(CompanyFilingsData):
    """Yahoo CompanyFilings Data."""

    exhibits: Optional[dict[str, str]] = Field(default=None, description="첨부 문서 (이름 → 링크)")


class YahooCompanyFilingsFetcher(LocalFetcher[YahooCompanyFilingsQueryParams, list[YahooCompanyFilingsData]]):
    """Yahoo CompanyFilings Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooCompanyFilingsQueryParams:
        return YahooCompanyFilingsQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooCompanyFilingsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return filing_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).sec_filings, query.form_type, query.limit)

    @staticmethod
    def transform_data(query: YahooCompanyFilingsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooCompanyFilingsData]:
        return [YahooCompanyFilingsData.model_validate(d) for d in data]
