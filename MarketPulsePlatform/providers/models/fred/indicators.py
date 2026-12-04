"""FRED 지표 모델 — 분류(category)로 고른 시리즈 하나 + FRED 가 계산한 변화 칸 (units chg · ch1 · pch · pc1).

시리즈 표는 utils/helpers.INDICATORS. 받아 오기: 원 시리즈와 units 칸마다 같은 시리즈를 동시에 받아 날짜로 붙인다
(원 시리즈가 실패하면 오류, units 칸이 실패하면 그 칸만 비우고 경고).
공식 문서: https://fred.stlouisfed.org/docs/api/fred/series_observations.html (units)
"""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.gdp_real import GdpRealData, GdpRealQueryParams
from MarketPulsePlatform.core.standard_models.consumer_price_index import ConsumerPriceIndexData, ConsumerPriceIndexQueryParams
from MarketPulsePlatform.core.standard_models.unemployment import UnemploymentData, UnemploymentQueryParams
from MarketPulsePlatform.core.standard_models.interest_rate import InterestRateData, InterestRateQueryParams
from MarketPulsePlatform.core.standard_models.employment import EmploymentData, EmploymentQueryParams
from MarketPulsePlatform.core.standard_models.industrial_production import IndustrialProductionData, IndustrialProductionQueryParams
from MarketPulsePlatform.core.standard_models.consumer_sentiment import ConsumerSentimentData, ConsumerSentimentQueryParams
from MarketPulsePlatform.core.standard_models.housing_starts import HousingStartsData, HousingStartsQueryParams
from MarketPulsePlatform.core.standard_models.retail_sales import RetailSalesData, RetailSalesQueryParams
from MarketPulsePlatform.core.standard_models.non_farm_payrolls import NonFarmPayrollsData, NonFarmPayrollsQueryParams
from MarketPulsePlatform.core.standard_models.fed_balance_sheet import FedBalanceSheetData, FedBalanceSheetQueryParams
from MarketPulsePlatform.providers.models.fred.utils.helpers import INDICATORS, indicator_category, indicator_rows, us_only


# ── GdpReal ──
class FredGdpRealQueryParams(GdpRealQueryParams):
    """FRED GdpReal Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["GdpReal"]["categories"])}}

    category: str = Field(default="real_growth", description="분류 — real_growth, real, real_per_capita, nominal")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("GdpReal", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return us_only(v)


class FredGdpRealData(GdpRealData):
    """FRED GdpReal Data."""

    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_quarter: Optional[float] = Field(default=None, description="직전 분기 대비 변화율 (%)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredGdpRealFetcher(ApiFetcher[FredGdpRealQueryParams, list[FredGdpRealData]]):
    """FRED GdpReal Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredGdpRealQueryParams:
        return FredGdpRealQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredGdpRealQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("GdpReal", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredGdpRealQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredGdpRealData]:
        return [FredGdpRealData.model_validate(d) for d in data]


# ── ConsumerPriceIndex ──
class FredConsumerPriceIndexQueryParams(ConsumerPriceIndexQueryParams):
    """FRED ConsumerPriceIndex Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["ConsumerPriceIndex"]["categories"])}}

    category: str = Field(default="all_items", description="분류 — all_items, core, food, energy, shelter, transportation, medical")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("ConsumerPriceIndex", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return us_only(v)


class FredConsumerPriceIndexData(ConsumerPriceIndexData):
    """FRED ConsumerPriceIndex Data."""

    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredConsumerPriceIndexFetcher(ApiFetcher[FredConsumerPriceIndexQueryParams, list[FredConsumerPriceIndexData]]):
    """FRED ConsumerPriceIndex Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredConsumerPriceIndexQueryParams:
        return FredConsumerPriceIndexQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredConsumerPriceIndexQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("ConsumerPriceIndex", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredConsumerPriceIndexQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredConsumerPriceIndexData]:
        return [FredConsumerPriceIndexData.model_validate(d) for d in data]


# ── Unemployment ──
class FredUnemploymentQueryParams(UnemploymentQueryParams):
    """FRED Unemployment Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["Unemployment"]["categories"])}}

    category: str = Field(default="total", description="분류 — total, u6, age_16_19, age_20_24, age_25_54, age_55_plus")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("Unemployment", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return us_only(v)


class FredUnemploymentData(UnemploymentData):
    """FRED Unemployment Data."""

    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")


class FredUnemploymentFetcher(ApiFetcher[FredUnemploymentQueryParams, list[FredUnemploymentData]]):
    """FRED Unemployment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredUnemploymentQueryParams:
        return FredUnemploymentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredUnemploymentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("Unemployment", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredUnemploymentQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredUnemploymentData]:
        return [FredUnemploymentData.model_validate(d) for d in data]


# ── InterestRate ──
class FredInterestRateQueryParams(InterestRateQueryParams):
    """FRED InterestRate Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["InterestRate"]["categories"])}}

    category: str = Field(default="federal_funds", description="분류 — federal_funds, treasury_3m, treasury_6m, treasury_1y, treasury_2y, treasury_5y, treasury_10y, treasury_30y, prime_lending")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("InterestRate", v)


class FredInterestRateData(InterestRateData):
    """FRED InterestRate Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change: Optional[float] = Field(default=None, description="직전 관측 대비 변화")


class FredInterestRateFetcher(ApiFetcher[FredInterestRateQueryParams, list[FredInterestRateData]]):
    """FRED InterestRate Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredInterestRateQueryParams:
        return FredInterestRateQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredInterestRateQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("InterestRate", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredInterestRateQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredInterestRateData]:
        return [FredInterestRateData.model_validate(d) for d in data]


# ── Employment ──
class FredEmploymentQueryParams(EmploymentQueryParams):
    """FRED Employment Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["Employment"]["categories"])}}

    category: str = Field(default="nonfarm_payroll", description="분류 — nonfarm_payroll, civilian_employment, labor_force, employment_population_ratio, participation_rate")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("Employment", v)


class FredEmploymentData(EmploymentData):
    """FRED Employment Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_month_percent: Optional[float] = Field(default=None, description="직전 달 대비 변화율 (%)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredEmploymentFetcher(ApiFetcher[FredEmploymentQueryParams, list[FredEmploymentData]]):
    """FRED Employment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredEmploymentQueryParams:
        return FredEmploymentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredEmploymentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("Employment", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredEmploymentQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredEmploymentData]:
        return [FredEmploymentData.model_validate(d) for d in data]


# ── IndustrialProduction ──
class FredIndustrialProductionQueryParams(IndustrialProductionQueryParams):
    """FRED IndustrialProduction Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["IndustrialProduction"]["categories"])}}

    category: str = Field(default="total", description="분류 — total, manufacturing, mining, utilities")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("IndustrialProduction", v)


class FredIndustrialProductionData(IndustrialProductionData):
    """FRED IndustrialProduction Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredIndustrialProductionFetcher(ApiFetcher[FredIndustrialProductionQueryParams, list[FredIndustrialProductionData]]):
    """FRED IndustrialProduction Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredIndustrialProductionQueryParams:
        return FredIndustrialProductionQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredIndustrialProductionQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("IndustrialProduction", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredIndustrialProductionQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredIndustrialProductionData]:
        return [FredIndustrialProductionData.model_validate(d) for d in data]


# ── ConsumerSentiment ──
class FredConsumerSentimentQueryParams(ConsumerSentimentQueryParams):
    """FRED ConsumerSentiment Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["ConsumerSentiment"]["categories"])}}

    category: str = Field(default="michigan", description="분류 — michigan")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("ConsumerSentiment", v)


class FredConsumerSentimentData(ConsumerSentimentData):
    """FRED ConsumerSentiment Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredConsumerSentimentFetcher(ApiFetcher[FredConsumerSentimentQueryParams, list[FredConsumerSentimentData]]):
    """FRED ConsumerSentiment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredConsumerSentimentQueryParams:
        return FredConsumerSentimentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredConsumerSentimentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("ConsumerSentiment", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredConsumerSentimentQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredConsumerSentimentData]:
        return [FredConsumerSentimentData.model_validate(d) for d in data]


# ── HousingStarts ──
class FredHousingStartsQueryParams(HousingStartsQueryParams):
    """FRED HousingStarts Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["HousingStarts"]["categories"])}}

    category: str = Field(default="total", description="분류 — total, single_family, permits")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("HousingStarts", v)


class FredHousingStartsData(HousingStartsData):
    """FRED HousingStarts Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredHousingStartsFetcher(ApiFetcher[FredHousingStartsQueryParams, list[FredHousingStartsData]]):
    """FRED HousingStarts Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredHousingStartsQueryParams:
        return FredHousingStartsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredHousingStartsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("HousingStarts", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredHousingStartsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredHousingStartsData]:
        return [FredHousingStartsData.model_validate(d) for d in data]


# ── RetailSales ──
class FredRetailSalesQueryParams(RetailSalesQueryParams):
    """FRED RetailSales Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["RetailSales"]["categories"])}}

    category: str = Field(default="total", description="분류 — total, retail_trade, excluding_autos, gasoline_stations, food_service")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("RetailSales", v)


class FredRetailSalesData(RetailSalesData):
    """FRED RetailSales Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredRetailSalesFetcher(ApiFetcher[FredRetailSalesQueryParams, list[FredRetailSalesData]]):
    """FRED RetailSales Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredRetailSalesQueryParams:
        return FredRetailSalesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredRetailSalesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("RetailSales", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredRetailSalesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredRetailSalesData]:
        return [FredRetailSalesData.model_validate(d) for d in data]


# ── NonFarmPayrolls ──
class FredNonFarmPayrollsQueryParams(NonFarmPayrollsQueryParams):
    """FRED NonFarmPayrolls Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["NonFarmPayrolls"]["categories"])}}

    category: str = Field(default="total", description="분류 — total, private, government, manufacturing")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("NonFarmPayrolls", v)


class FredNonFarmPayrollsData(NonFarmPayrollsData):
    """FRED NonFarmPayrolls Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_month: Optional[float] = Field(default=None, description="직전 달 대비 변화 (%는 변화율 칸)")
    change_year: Optional[float] = Field(default=None, description="1년 전 대비 변화 (pc1 이면 %)")


class FredNonFarmPayrollsFetcher(ApiFetcher[FredNonFarmPayrollsQueryParams, list[FredNonFarmPayrollsData]]):
    """FRED NonFarmPayrolls Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredNonFarmPayrollsQueryParams:
        return FredNonFarmPayrollsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredNonFarmPayrollsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("NonFarmPayrolls", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredNonFarmPayrollsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredNonFarmPayrollsData]:
        return [FredNonFarmPayrollsData.model_validate(d) for d in data]


# ── FedBalanceSheet ──
class FredFedBalanceSheetQueryParams(FedBalanceSheetQueryParams):
    """FRED FedBalanceSheet Query."""

    __json_schema_extra__ = {"category": {"choices": list(INDICATORS["FedBalanceSheet"]["categories"])}}

    category: str = Field(default="total_assets", description="분류 — total_assets, treasuries, mbs, reserves")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return indicator_category("FedBalanceSheet", v)


class FredFedBalanceSheetData(FedBalanceSheetData):
    """FRED FedBalanceSheet Data."""

    country: Optional[str] = Field(default=None, description="국가")
    category: Optional[str] = Field(default=None, description="분류")
    series_id: Optional[str] = Field(default=None, description="FRED 시리즈 ID")
    change_week: Optional[float] = Field(default=None, description="직전 주 대비 변화")


class FredFedBalanceSheetFetcher(ApiFetcher[FredFedBalanceSheetQueryParams, list[FredFedBalanceSheetData]]):
    """FRED FedBalanceSheet Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredFedBalanceSheetQueryParams:
        return FredFedBalanceSheetQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredFedBalanceSheetQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return await indicator_rows("FedBalanceSheet", query.category, require_key(credentials, "fred"), query.start_date, query.end_date)

    @staticmethod
    def transform_data(query: FredFedBalanceSheetQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FredFedBalanceSheetData]:
        return [FredFedBalanceSheetData.model_validate(d) for d in data]
