"""FRED provider — 미 연준(세인트루이스) 경제 데이터: 시계열 · 지표 · 묶음 · 수익률 곡선 (무료 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.fred.bundles import (
    FredKeyEconomicIndicatorsFetcher, FredEconomicRegimeFetcher, FredInflationDecompositionFetcher, FredLaborMarketIndicatorsFetcher, FredFinancialConditionsFetcher, FredMarketSentimentFetcher, FredEconomicRegimeHistoryFetcher, FredPhillipsCurveFetcher, FredJobsBreakdownFetcher, FredMarketSentimentHistoryFetcher, FredRealRatesFetcher, FredActivityIndicatorsFetcher, FredYieldCurveHistoryFetcher, FredInitialClaimsFetcher,
)
from MarketPulsePlatform.providers.models.fred.indicators import (
    FredGdpRealFetcher, FredConsumerPriceIndexFetcher, FredUnemploymentFetcher, FredInterestRateFetcher, FredEmploymentFetcher, FredIndustrialProductionFetcher, FredConsumerSentimentFetcher, FredHousingStartsFetcher, FredRetailSalesFetcher, FredNonFarmPayrollsFetcher, FredFedBalanceSheetFetcher,
)
from MarketPulsePlatform.providers.models.fred.series import FredSeriesFetcher
from MarketPulsePlatform.providers.models.fred.series_search import FredSeriesSearchFetcher
from MarketPulsePlatform.providers.models.fred.themes import FredThemeSeriesFetcher
from MarketPulsePlatform.providers.models.fred.yield_curve import FredYieldCurveFetcher

fred_provider = Provider(
    name="fred",
    description="Federal Reserve Economic Data",
    website="https://fred.stlouisfed.org",
    credentials=["api_key"],
    fetcher_dict={
        "FredSeries": FredSeriesFetcher,
        "FredSearch": FredSeriesSearchFetcher,
        "ThemeSeries": FredThemeSeriesFetcher,
        "YieldCurve": FredYieldCurveFetcher,
        "GdpReal": FredGdpRealFetcher,
        "ConsumerPriceIndex": FredConsumerPriceIndexFetcher,
        "Unemployment": FredUnemploymentFetcher,
        "FredInterestRate": FredInterestRateFetcher,
        "FredEmployment": FredEmploymentFetcher,
        "FredIndustrialProduction": FredIndustrialProductionFetcher,
        "UniversityOfMichigan": FredConsumerSentimentFetcher,
        "FredHousingStarts": FredHousingStartsFetcher,
        "FredRetailSales": FredRetailSalesFetcher,
        "NonFarmPayrolls": FredNonFarmPayrollsFetcher,
        "FredFedBalanceSheet": FredFedBalanceSheetFetcher,
        "KeyEconomicIndicators": FredKeyEconomicIndicatorsFetcher,
        "EconomicRegime": FredEconomicRegimeFetcher,
        "InflationDecomposition": FredInflationDecompositionFetcher,
        "LaborMarketIndicators": FredLaborMarketIndicatorsFetcher,
        "FinancialConditions": FredFinancialConditionsFetcher,
        "MarketSentiment": FredMarketSentimentFetcher,
        "EconomicRegimeHistory": FredEconomicRegimeHistoryFetcher,
        "PhillipsCurve": FredPhillipsCurveFetcher,
        "JobsBreakdown": FredJobsBreakdownFetcher,
        "MarketSentimentHistory": FredMarketSentimentHistoryFetcher,
        "FredRealRates": FredRealRatesFetcher,
        "FredPmi": FredActivityIndicatorsFetcher,
        "YieldCurveHistory": FredYieldCurveHistoryFetcher,
        "FredInitialClaims": FredInitialClaimsFetcher,
    },
    cache_ttl=60 * 60,  # 일 · 주 · 월 통계 — 실제 캐시는 CACHE_PROVIDERS 에 fred 가 있을 때만
)
