"""Yahoo 경영진 — Ticker.info 의 companyOfficers.

exe(사용자 PC)에서 도는 LocalFetcher — yfinance 는 extract 안에서 import 한다 (서버는 yfinance 없이 뜬다).
yfinance 문서: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.core.standard_models.company_management import CompanyManagementData, CompanyManagementQueryParams
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import management_rows


class YahooCompanyManagementQueryParams(CompanyManagementQueryParams):
    """Yahoo CompanyManagement Query."""


class YahooCompanyManagementData(CompanyManagementData):
    """Yahoo CompanyManagement Data."""

    year_born: Optional[int] = Field(default=None, description="출생 연도")
    exercised_value: Optional[float] = Field(default=None, description="행사한 스톡옵션 가치")


class YahooCompanyManagementFetcher(LocalFetcher[YahooCompanyManagementQueryParams, list[YahooCompanyManagementData]]):
    """Yahoo CompanyManagement Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooCompanyManagementQueryParams:
        return YahooCompanyManagementQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooCompanyManagementQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다

        return management_rows(query.symbol.upper(), yf.Ticker(query.symbol.upper()).info or {})

    @staticmethod
    def transform_data(query: YahooCompanyManagementQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooCompanyManagementData]:
        return [YahooCompanyManagementData.model_validate(d) for d in data]
