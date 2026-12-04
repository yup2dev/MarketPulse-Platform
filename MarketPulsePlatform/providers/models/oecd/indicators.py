"""OECD 지표 — SDMX 데이터 API (키 없음) 를 CSV 로 받아 나라 · 날짜 행으로.

질의 표(데이터흐름 · 키 · 변형)는 utils/helpers.DATASETS — 2026-12-02 구조 질의 · 표본으로 확인한 값이다.
나라는 ISO3 코드(쉼표로 여러 개, 자주 쓰는 이름은 바꿔 준다), 비우면 USA. 데이터가 없으면(404) 빈 결과.
공식: https://sdmx.oecd.org/public/rest (OECD Data API, SDMX 2.1)
"""
from typing import Any, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.consumer_price_index import ConsumerPriceIndexData, ConsumerPriceIndexQueryParams
from MarketPulsePlatform.core.standard_models.unemployment import UnemploymentData, UnemploymentQueryParams
from MarketPulsePlatform.core.standard_models.country_interest_rates import CountryInterestRatesData, CountryInterestRatesQueryParams
from MarketPulsePlatform.core.standard_models.share_price_index import SharePriceIndexData, SharePriceIndexQueryParams
from MarketPulsePlatform.core.standard_models.composite_leading_indicator import CompositeLeadingIndicatorData, CompositeLeadingIndicatorQueryParams
from MarketPulsePlatform.core.standard_models.house_price_index import HousePriceIndexData, HousePriceIndexQueryParams
from MarketPulsePlatform.core.standard_models.gdp_real import GdpRealData, GdpRealQueryParams
from MarketPulsePlatform.core.standard_models.gdp_nominal import GdpNominalData, GdpNominalQueryParams
from MarketPulsePlatform.core.standard_models.gdp_forecast import GdpForecastData, GdpForecastQueryParams
from MarketPulsePlatform.providers.models.oecd.utils.helpers import DATASETS, countries, csv_rows, data_url, period_param, unit_of, variant

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MarketPulse/1.0)"}


class OecdConsumerPriceIndexQueryParams(ConsumerPriceIndexQueryParams):
    """OECD ConsumerPriceIndex Query."""

    __json_schema_extra__ = {"transform": {"choices": list(DATASETS["ConsumerPriceIndex"]["variants"])}}

    transform: str = Field(default=DATASETS["ConsumerPriceIndex"]["default"], description="변형 — yoy 전년 동월 대비 · mom 전월 대비 · index 지수")

    @field_validator("transform", mode="before")
    @classmethod
    def _variant(cls, v: Any) -> Optional[str]:
        return variant("ConsumerPriceIndex", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdConsumerPriceIndexData(ConsumerPriceIndexData):
    """OECD ConsumerPriceIndex Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdConsumerPriceIndexFetcher(ApiFetcher[OecdConsumerPriceIndexQueryParams, list[OecdConsumerPriceIndexData]]):
    """OECD ConsumerPriceIndex Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdConsumerPriceIndexQueryParams:
        return OecdConsumerPriceIndexQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdConsumerPriceIndexQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = query.transform
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "ConsumerPriceIndex"),
                  "endPeriod": period_param(query.end_date, "ConsumerPriceIndex")}
        try:
            text = await http.amake_text_request(data_url("ConsumerPriceIndex", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("ConsumerPriceIndex", text, unit_of("ConsumerPriceIndex", chosen))

    @staticmethod
    def transform_data(query: OecdConsumerPriceIndexQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdConsumerPriceIndexData]:
        return [OecdConsumerPriceIndexData.model_validate(d) for d in data]


class OecdUnemploymentQueryParams(UnemploymentQueryParams):
    """OECD Unemployment Query."""

    __json_schema_extra__ = {"adjustment": {"choices": list(DATASETS["Unemployment"]["variants"])}}

    adjustment: str = Field(default=DATASETS["Unemployment"]["default"], description="계절 조정 — seasonally_adjusted · not_adjusted")

    @field_validator("adjustment", mode="before")
    @classmethod
    def _variant(cls, v: Any) -> Optional[str]:
        return variant("Unemployment", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdUnemploymentData(UnemploymentData):
    """OECD Unemployment Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdUnemploymentFetcher(ApiFetcher[OecdUnemploymentQueryParams, list[OecdUnemploymentData]]):
    """OECD Unemployment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdUnemploymentQueryParams:
        return OecdUnemploymentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdUnemploymentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = query.adjustment
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "Unemployment"),
                  "endPeriod": period_param(query.end_date, "Unemployment")}
        try:
            text = await http.amake_text_request(data_url("Unemployment", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("Unemployment", text, unit_of("Unemployment", chosen))

    @staticmethod
    def transform_data(query: OecdUnemploymentQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdUnemploymentData]:
        return [OecdUnemploymentData.model_validate(d) for d in data]


class OecdCountryInterestRatesQueryParams(CountryInterestRatesQueryParams):
    """OECD CountryInterestRates Query."""

    __json_schema_extra__ = {"duration": {"choices": list(DATASETS["CountryInterestRates"]["variants"])}}

    duration: str = Field(default=DATASETS["CountryInterestRates"]["default"], description="금리 — short 3개월 · long 10년 국채 · immediate 콜")

    @field_validator("duration", mode="before")
    @classmethod
    def _variant(cls, v: Any) -> Optional[str]:
        return variant("CountryInterestRates", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdCountryInterestRatesData(CountryInterestRatesData):
    """OECD CountryInterestRates Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdCountryInterestRatesFetcher(ApiFetcher[OecdCountryInterestRatesQueryParams, list[OecdCountryInterestRatesData]]):
    """OECD CountryInterestRates Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdCountryInterestRatesQueryParams:
        return OecdCountryInterestRatesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdCountryInterestRatesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = query.duration
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "CountryInterestRates"),
                  "endPeriod": period_param(query.end_date, "CountryInterestRates")}
        try:
            text = await http.amake_text_request(data_url("CountryInterestRates", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("CountryInterestRates", text, unit_of("CountryInterestRates", chosen))

    @staticmethod
    def transform_data(query: OecdCountryInterestRatesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdCountryInterestRatesData]:
        return [OecdCountryInterestRatesData.model_validate(d) for d in data]


class OecdSharePriceIndexQueryParams(SharePriceIndexQueryParams):
    """OECD SharePriceIndex Query."""

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdSharePriceIndexData(SharePriceIndexData):
    """OECD SharePriceIndex Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdSharePriceIndexFetcher(ApiFetcher[OecdSharePriceIndexQueryParams, list[OecdSharePriceIndexData]]):
    """OECD SharePriceIndex Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdSharePriceIndexQueryParams:
        return OecdSharePriceIndexQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdSharePriceIndexQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = None
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "SharePriceIndex"),
                  "endPeriod": period_param(query.end_date, "SharePriceIndex")}
        try:
            text = await http.amake_text_request(data_url("SharePriceIndex", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("SharePriceIndex", text, unit_of("SharePriceIndex", chosen))

    @staticmethod
    def transform_data(query: OecdSharePriceIndexQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdSharePriceIndexData]:
        return [OecdSharePriceIndexData.model_validate(d) for d in data]


class OecdCompositeLeadingIndicatorQueryParams(CompositeLeadingIndicatorQueryParams):
    """OECD CompositeLeadingIndicator Query."""

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdCompositeLeadingIndicatorData(CompositeLeadingIndicatorData):
    """OECD CompositeLeadingIndicator Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdCompositeLeadingIndicatorFetcher(ApiFetcher[OecdCompositeLeadingIndicatorQueryParams, list[OecdCompositeLeadingIndicatorData]]):
    """OECD CompositeLeadingIndicator Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdCompositeLeadingIndicatorQueryParams:
        return OecdCompositeLeadingIndicatorQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdCompositeLeadingIndicatorQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = None
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "CompositeLeadingIndicator"),
                  "endPeriod": period_param(query.end_date, "CompositeLeadingIndicator")}
        try:
            text = await http.amake_text_request(data_url("CompositeLeadingIndicator", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("CompositeLeadingIndicator", text, unit_of("CompositeLeadingIndicator", chosen))

    @staticmethod
    def transform_data(query: OecdCompositeLeadingIndicatorQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdCompositeLeadingIndicatorData]:
        return [OecdCompositeLeadingIndicatorData.model_validate(d) for d in data]


class OecdHousePriceIndexQueryParams(HousePriceIndexQueryParams):
    """OECD HousePriceIndex Query."""

    __json_schema_extra__ = {"price": {"choices": list(DATASETS["HousePriceIndex"]["variants"])}}

    price: str = Field(default=DATASETS["HousePriceIndex"]["default"], description="가격 — nominal 명목 · real 실질")

    @field_validator("price", mode="before")
    @classmethod
    def _variant(cls, v: Any) -> Optional[str]:
        return variant("HousePriceIndex", v)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdHousePriceIndexData(HousePriceIndexData):
    """OECD HousePriceIndex Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdHousePriceIndexFetcher(ApiFetcher[OecdHousePriceIndexQueryParams, list[OecdHousePriceIndexData]]):
    """OECD HousePriceIndex Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdHousePriceIndexQueryParams:
        return OecdHousePriceIndexQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdHousePriceIndexQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = query.price
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "HousePriceIndex"),
                  "endPeriod": period_param(query.end_date, "HousePriceIndex")}
        try:
            text = await http.amake_text_request(data_url("HousePriceIndex", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("HousePriceIndex", text, unit_of("HousePriceIndex", chosen))

    @staticmethod
    def transform_data(query: OecdHousePriceIndexQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdHousePriceIndexData]:
        return [OecdHousePriceIndexData.model_validate(d) for d in data]


class OecdGdpRealQueryParams(GdpRealQueryParams):
    """OECD GdpReal Query."""

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdGdpRealData(GdpRealData):
    """OECD GdpReal Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdGdpRealFetcher(ApiFetcher[OecdGdpRealQueryParams, list[OecdGdpRealData]]):
    """OECD GdpReal Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdGdpRealQueryParams:
        return OecdGdpRealQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdGdpRealQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = None
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "GdpReal"),
                  "endPeriod": period_param(query.end_date, "GdpReal")}
        try:
            text = await http.amake_text_request(data_url("GdpReal", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("GdpReal", text, unit_of("GdpReal", chosen))

    @staticmethod
    def transform_data(query: OecdGdpRealQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdGdpRealData]:
        return [OecdGdpRealData.model_validate(d) for d in data]


class OecdGdpNominalQueryParams(GdpNominalQueryParams):
    """OECD GdpNominal Query."""

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdGdpNominalData(GdpNominalData):
    """OECD GdpNominal Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdGdpNominalFetcher(ApiFetcher[OecdGdpNominalQueryParams, list[OecdGdpNominalData]]):
    """OECD GdpNominal Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdGdpNominalQueryParams:
        return OecdGdpNominalQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdGdpNominalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = None
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "GdpNominal"),
                  "endPeriod": period_param(query.end_date, "GdpNominal")}
        try:
            text = await http.amake_text_request(data_url("GdpNominal", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("GdpNominal", text, unit_of("GdpNominal", chosen))

    @staticmethod
    def transform_data(query: OecdGdpNominalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdGdpNominalData]:
        return [OecdGdpNominalData.model_validate(d) for d in data]


class OecdGdpForecastQueryParams(GdpForecastQueryParams):
    """OECD GdpForecast Query."""

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        return ",".join(countries(v))


class OecdGdpForecastData(GdpForecastData):
    """OECD GdpForecast Data."""

    country_name: Optional[str] = Field(default=None, description="나라 이름")
    unit: Optional[str] = Field(default=None, description="단위")


class OecdGdpForecastFetcher(ApiFetcher[OecdGdpForecastQueryParams, list[OecdGdpForecastData]]):
    """OECD GdpForecast Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> OecdGdpForecastQueryParams:
        return OecdGdpForecastQueryParams(**params)

    @staticmethod
    async def aextract_data(query: OecdGdpForecastQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        chosen = None
        params = {"format": "csvfilewithlabels", "startPeriod": period_param(query.start_date, "GdpForecast"),
                  "endPeriod": period_param(query.end_date, "GdpForecast")}
        try:
            text = await http.amake_text_request(data_url("GdpForecast", (query.country or "USA").split(","), chosen), timeout=60,
                                                 params={k: v for k, v in params.items() if v}, headers=HEADERS)
        except http.HttpStatusError as exc:
            if exc.detail.get("upstream_status") == 404:   # 그 나라 · 기간 데이터 없음
                return []
            raise
        return csv_rows("GdpForecast", text, unit_of("GdpForecast", chosen))

    @staticmethod
    def transform_data(query: OecdGdpForecastQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[OecdGdpForecastData]:
        return [OecdGdpForecastData.model_validate(d) for d in data]
