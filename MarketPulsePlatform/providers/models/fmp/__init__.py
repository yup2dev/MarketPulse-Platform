"""FMP provider — Financial Modeling Prep: 시세 · 개요 · 재무제표 · 애널리스트 · 부문 매출 · 검색 · 등락 상위 · 지수 구성 · 국채 금리 (키 필요)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.fmp.analyst import FmpAnalystRecommendationsFetcher, FmpAnalystRatingsFetcher
from MarketPulsePlatform.providers.models.fmp.estimates import FmpEquityEstimatesFetcher
from MarketPulsePlatform.providers.models.fmp.index_constituents import FmpIndexConstituentsFetcher
from MarketPulsePlatform.providers.models.fmp.movers import FmpEquityActiveFetcher, FmpEquityGainersFetcher, FmpEquityLosersFetcher
from MarketPulsePlatform.providers.models.fmp.profile import FmpEquityInfoFetcher
from MarketPulsePlatform.providers.models.fmp.quote import FmpEquityQuoteFetcher
from MarketPulsePlatform.providers.models.fmp.revenue_segments import FmpRevenueSegmentsFetcher
from MarketPulsePlatform.providers.models.fmp.search import FmpEquitySearchFetcher
from MarketPulsePlatform.providers.models.fmp.statements import FmpIncomeStatementFetcher, FmpBalanceSheetFetcher, FmpCashFlowFetcher, FmpFinancialsFetcher
from MarketPulsePlatform.providers.models.fmp.yield_curve import FmpYieldCurveFetcher

fmp_provider = Provider(
    name="fmp",
    description="Financial Modeling Prep — 미국 주식 시세 · 재무 · 애널리스트",
    website="https://financialmodelingprep.com",
    credentials=["api_key"],
    fetcher_dict={
        "EquityQuote": FmpEquityQuoteFetcher,
        "EquityInfo": FmpEquityInfoFetcher,
        "IncomeStatement": FmpIncomeStatementFetcher,
        "BalanceSheet": FmpBalanceSheetFetcher,
        "CashFlow": FmpCashFlowFetcher,
        "Financials": FmpFinancialsFetcher,
        "AnalystEstimates": FmpEquityEstimatesFetcher,
        "AnalystRecommendations": FmpAnalystRecommendationsFetcher,
        "AnalystRatings": FmpAnalystRatingsFetcher,
        "RevenueSegments": FmpRevenueSegmentsFetcher,
        "EquitySearch": FmpEquitySearchFetcher,
        "EquityActive": FmpEquityActiveFetcher,
        "EquityGainers": FmpEquityGainersFetcher,
        "EquityLosers": FmpEquityLosersFetcher,
        "IndexConstituents": FmpIndexConstituentsFetcher,
        "YieldCurve": FmpYieldCurveFetcher,
    },
    cache_ttl=15 * 60,  # 시세 · 등락은 장중에 바뀐다 — 실제 캐시는 CACHE_PROVIDERS 에 fmp 가 있을 때만
)
