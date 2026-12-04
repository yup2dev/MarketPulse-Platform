"""FRED 묶음 모델 — 칸마다 시리즈를 동시에 받아 날짜로 합친다 (계산 없음).

시리즈 표는 utils/helpers.SNAPSHOT_BUNDLES (기준일까지 최근 N개) · HISTORY_BUNDLES (기간 전부).
칸 하나가 실패하면 그 칸만 비우고 경고 · metadata["missing"] 으로 남긴다. 필수 칸(경기 국면의 성장률 · CPI)이 실패하면 오류.
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import ApiFetcher, MetaResult
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.key_economic_indicators import KeyEconomicIndicatorsData, KeyEconomicIndicatorsQueryParams
from MarketPulsePlatform.core.standard_models.economic_regime import EconomicRegimeData, EconomicRegimeQueryParams
from MarketPulsePlatform.core.standard_models.inflation_decomposition import InflationDecompositionData, InflationDecompositionQueryParams
from MarketPulsePlatform.core.standard_models.labor_market_indicators import LaborMarketIndicatorsData, LaborMarketIndicatorsQueryParams
from MarketPulsePlatform.core.standard_models.financial_conditions import FinancialConditionsData, FinancialConditionsQueryParams
from MarketPulsePlatform.core.standard_models.market_sentiment import MarketSentimentData, MarketSentimentQueryParams
from MarketPulsePlatform.core.standard_models.economic_regime_history import EconomicRegimeHistoryData, EconomicRegimeHistoryQueryParams
from MarketPulsePlatform.core.standard_models.phillips_curve import PhillipsCurveData, PhillipsCurveQueryParams
from MarketPulsePlatform.core.standard_models.jobs_breakdown import JobsBreakdownData, JobsBreakdownQueryParams
from MarketPulsePlatform.core.standard_models.market_sentiment_history import MarketSentimentHistoryData, MarketSentimentHistoryQueryParams
from MarketPulsePlatform.core.standard_models.real_rates import RealRatesData, RealRatesQueryParams
from MarketPulsePlatform.core.standard_models.activity_indicators import ActivityIndicatorsData, ActivityIndicatorsQueryParams
from MarketPulsePlatform.core.standard_models.yield_curve_history import YieldCurveHistoryData, YieldCurveHistoryQueryParams
from MarketPulsePlatform.core.standard_models.initial_claims import InitialClaimsData, InitialClaimsQueryParams
from MarketPulsePlatform.providers.models.fred.utils.helpers import bundle_rows


# ── KeyEconomicIndicators ──
class FredKeyEconomicIndicatorsQueryParams(KeyEconomicIndicatorsQueryParams):
    """FRED KeyEconomicIndicators Query."""


class FredKeyEconomicIndicatorsData(KeyEconomicIndicatorsData):
    """FRED KeyEconomicIndicators Data."""


class FredKeyEconomicIndicatorsFetcher(ApiFetcher[FredKeyEconomicIndicatorsQueryParams, list[FredKeyEconomicIndicatorsData]]):
    """FRED KeyEconomicIndicators Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredKeyEconomicIndicatorsQueryParams:
        return FredKeyEconomicIndicatorsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredKeyEconomicIndicatorsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("KeyEconomicIndicators", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredKeyEconomicIndicatorsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredKeyEconomicIndicatorsData]]:
        return MetaResult(result=[FredKeyEconomicIndicatorsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── EconomicRegime ──
class FredEconomicRegimeQueryParams(EconomicRegimeQueryParams):
    """FRED EconomicRegime Query."""


class FredEconomicRegimeData(EconomicRegimeData):
    """FRED EconomicRegime Data."""


class FredEconomicRegimeFetcher(ApiFetcher[FredEconomicRegimeQueryParams, list[FredEconomicRegimeData]]):
    """FRED EconomicRegime Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredEconomicRegimeQueryParams:
        return FredEconomicRegimeQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredEconomicRegimeQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("EconomicRegime", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredEconomicRegimeQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredEconomicRegimeData]]:
        return MetaResult(result=[FredEconomicRegimeData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── InflationDecomposition ──
class FredInflationDecompositionQueryParams(InflationDecompositionQueryParams):
    """FRED InflationDecomposition Query."""


class FredInflationDecompositionData(InflationDecompositionData):
    """FRED InflationDecomposition Data."""


class FredInflationDecompositionFetcher(ApiFetcher[FredInflationDecompositionQueryParams, list[FredInflationDecompositionData]]):
    """FRED InflationDecomposition Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredInflationDecompositionQueryParams:
        return FredInflationDecompositionQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredInflationDecompositionQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("InflationDecomposition", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredInflationDecompositionQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredInflationDecompositionData]]:
        return MetaResult(result=[FredInflationDecompositionData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── LaborMarketIndicators ──
class FredLaborMarketIndicatorsQueryParams(LaborMarketIndicatorsQueryParams):
    """FRED LaborMarketIndicators Query."""


class FredLaborMarketIndicatorsData(LaborMarketIndicatorsData):
    """FRED LaborMarketIndicators Data."""


class FredLaborMarketIndicatorsFetcher(ApiFetcher[FredLaborMarketIndicatorsQueryParams, list[FredLaborMarketIndicatorsData]]):
    """FRED LaborMarketIndicators Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredLaborMarketIndicatorsQueryParams:
        return FredLaborMarketIndicatorsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredLaborMarketIndicatorsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("LaborMarketIndicators", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredLaborMarketIndicatorsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredLaborMarketIndicatorsData]]:
        return MetaResult(result=[FredLaborMarketIndicatorsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── FinancialConditions ──
class FredFinancialConditionsQueryParams(FinancialConditionsQueryParams):
    """FRED FinancialConditions Query."""


class FredFinancialConditionsData(FinancialConditionsData):
    """FRED FinancialConditions Data."""


class FredFinancialConditionsFetcher(ApiFetcher[FredFinancialConditionsQueryParams, list[FredFinancialConditionsData]]):
    """FRED FinancialConditions Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredFinancialConditionsQueryParams:
        return FredFinancialConditionsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredFinancialConditionsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("FinancialConditions", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredFinancialConditionsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredFinancialConditionsData]]:
        return MetaResult(result=[FredFinancialConditionsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── MarketSentiment ──
class FredMarketSentimentQueryParams(MarketSentimentQueryParams):
    """FRED MarketSentiment Query."""


class FredMarketSentimentData(MarketSentimentData):
    """FRED MarketSentiment Data."""


class FredMarketSentimentFetcher(ApiFetcher[FredMarketSentimentQueryParams, list[FredMarketSentimentData]]):
    """FRED MarketSentiment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredMarketSentimentQueryParams:
        return FredMarketSentimentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredMarketSentimentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("MarketSentiment", require_key(credentials, "fred"), as_of=query.date)

    @staticmethod
    def transform_data(query: FredMarketSentimentQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredMarketSentimentData]]:
        return MetaResult(result=[FredMarketSentimentData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── EconomicRegimeHistory ──
class FredEconomicRegimeHistoryQueryParams(EconomicRegimeHistoryQueryParams):
    """FRED EconomicRegimeHistory Query."""


class FredEconomicRegimeHistoryData(EconomicRegimeHistoryData):
    """FRED EconomicRegimeHistory Data."""


class FredEconomicRegimeHistoryFetcher(ApiFetcher[FredEconomicRegimeHistoryQueryParams, list[FredEconomicRegimeHistoryData]]):
    """FRED EconomicRegimeHistory Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredEconomicRegimeHistoryQueryParams:
        return FredEconomicRegimeHistoryQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredEconomicRegimeHistoryQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("EconomicRegimeHistory", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredEconomicRegimeHistoryQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredEconomicRegimeHistoryData]]:
        return MetaResult(result=[FredEconomicRegimeHistoryData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── PhillipsCurve ──
class FredPhillipsCurveQueryParams(PhillipsCurveQueryParams):
    """FRED PhillipsCurve Query."""


class FredPhillipsCurveData(PhillipsCurveData):
    """FRED PhillipsCurve Data."""


class FredPhillipsCurveFetcher(ApiFetcher[FredPhillipsCurveQueryParams, list[FredPhillipsCurveData]]):
    """FRED PhillipsCurve Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredPhillipsCurveQueryParams:
        return FredPhillipsCurveQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredPhillipsCurveQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("PhillipsCurve", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredPhillipsCurveQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredPhillipsCurveData]]:
        return MetaResult(result=[FredPhillipsCurveData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── JobsBreakdown ──
class FredJobsBreakdownQueryParams(JobsBreakdownQueryParams):
    """FRED JobsBreakdown Query."""


class FredJobsBreakdownData(JobsBreakdownData):
    """FRED JobsBreakdown Data."""


class FredJobsBreakdownFetcher(ApiFetcher[FredJobsBreakdownQueryParams, list[FredJobsBreakdownData]]):
    """FRED JobsBreakdown Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredJobsBreakdownQueryParams:
        return FredJobsBreakdownQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredJobsBreakdownQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("JobsBreakdown", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredJobsBreakdownQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredJobsBreakdownData]]:
        return MetaResult(result=[FredJobsBreakdownData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── MarketSentimentHistory ──
class FredMarketSentimentHistoryQueryParams(MarketSentimentHistoryQueryParams):
    """FRED MarketSentimentHistory Query."""


class FredMarketSentimentHistoryData(MarketSentimentHistoryData):
    """FRED MarketSentimentHistory Data."""


class FredMarketSentimentHistoryFetcher(ApiFetcher[FredMarketSentimentHistoryQueryParams, list[FredMarketSentimentHistoryData]]):
    """FRED MarketSentimentHistory Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredMarketSentimentHistoryQueryParams:
        return FredMarketSentimentHistoryQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredMarketSentimentHistoryQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("MarketSentimentHistory", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredMarketSentimentHistoryQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredMarketSentimentHistoryData]]:
        return MetaResult(result=[FredMarketSentimentHistoryData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── RealRates ──
class FredRealRatesQueryParams(RealRatesQueryParams):
    """FRED RealRates Query."""


class FredRealRatesData(RealRatesData):
    """FRED RealRates Data."""


class FredRealRatesFetcher(ApiFetcher[FredRealRatesQueryParams, list[FredRealRatesData]]):
    """FRED RealRates Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredRealRatesQueryParams:
        return FredRealRatesQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredRealRatesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("RealRates", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredRealRatesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredRealRatesData]]:
        return MetaResult(result=[FredRealRatesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── ActivityIndicators ──
class FredActivityIndicatorsQueryParams(ActivityIndicatorsQueryParams):
    """FRED ActivityIndicators Query."""


class FredActivityIndicatorsData(ActivityIndicatorsData):
    """FRED ActivityIndicators Data."""


class FredActivityIndicatorsFetcher(ApiFetcher[FredActivityIndicatorsQueryParams, list[FredActivityIndicatorsData]]):
    """FRED ActivityIndicators Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredActivityIndicatorsQueryParams:
        return FredActivityIndicatorsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredActivityIndicatorsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("ActivityIndicators", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredActivityIndicatorsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredActivityIndicatorsData]]:
        return MetaResult(result=[FredActivityIndicatorsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── YieldCurveHistory ──
class FredYieldCurveHistoryQueryParams(YieldCurveHistoryQueryParams):
    """FRED YieldCurveHistory Query."""


class FredYieldCurveHistoryData(YieldCurveHistoryData):
    """FRED YieldCurveHistory Data."""


class FredYieldCurveHistoryFetcher(ApiFetcher[FredYieldCurveHistoryQueryParams, list[FredYieldCurveHistoryData]]):
    """FRED YieldCurveHistory Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredYieldCurveHistoryQueryParams:
        return FredYieldCurveHistoryQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredYieldCurveHistoryQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("YieldCurveHistory", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredYieldCurveHistoryQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredYieldCurveHistoryData]]:
        return MetaResult(result=[FredYieldCurveHistoryData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── InitialClaims ──
class FredInitialClaimsQueryParams(InitialClaimsQueryParams):
    """FRED InitialClaims Query."""


class FredInitialClaimsData(InitialClaimsData):
    """FRED InitialClaims Data."""


class FredInitialClaimsFetcher(ApiFetcher[FredInitialClaimsQueryParams, list[FredInitialClaimsData]]):
    """FRED InitialClaims Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FredInitialClaimsQueryParams:
        return FredInitialClaimsQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FredInitialClaimsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return await bundle_rows("InitialClaims", require_key(credentials, "fred"), start=query.start_date, end=query.end_date)

    @staticmethod
    def transform_data(query: FredInitialClaimsQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[FredInitialClaimsData]]:
        return MetaResult(result=[FredInitialClaimsData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
