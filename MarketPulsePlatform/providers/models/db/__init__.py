"""db provider — MarketPulse 배치가 적재한 중앙 DB 를 조회만 한다 (target=db).

세션은 앱이 넣어 준다 (DATABASE_URL → app.db → DbExtractor). fetcher 는 엔진 · 경로를 모른다.
    <모델>.py           fetcher — 동기 extract_data(…, db=세션)
    utils/helpers.py    함수 (값 변환 · 조회 · 행 만들기)
    utils/schema.py     읽는 테이블의 읽기 전용 정의 (주인은 적재 쪽)

모델 이름(키)은 표준 모델 이름과 같다 (EquityQuote · IndexConstituents …) — 같은 이름끼리 한 command 의 provider 선택지로 묶인다.
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.db.fx_rate import DbFxRateFetcher
from MarketPulsePlatform.providers.models.db.index_constituents import DbIndexConstituentsFetcher
from MarketPulsePlatform.providers.models.db.industry import (
    DbIndustryCompaniesFetcher, DbIndustryDataFetcher, DbIndustryDatasetsFetcher, DbIndustryListFetcher,
    DbIndustrySeriesFetcher, DbIndustrySummaryFetcher,
)
from MarketPulsePlatform.providers.models.db.institutions import (
    DbFundPerformanceFetcher, DbInstitutionalHoldingsFetcher, DbInstitutionsListFetcher, DbInstitutionsSummaryFetcher,
)
from MarketPulsePlatform.providers.models.db.news_events import DbNewsEventsFetcher
from MarketPulsePlatform.providers.models.db.profile import DbEquityInfoFetcher
from MarketPulsePlatform.providers.models.db.quant_snapshot import DbQuantSnapshotFetcher
from MarketPulsePlatform.providers.models.db.quote import DbEquityQuoteFetcher
from MarketPulsePlatform.providers.models.db.relations import DbCompanyRelationsFetcher
from MarketPulsePlatform.providers.models.db.research_reports import DbResearchReportsFetcher
from MarketPulsePlatform.providers.models.db.screener import DbEquityScreenerFetcher
from MarketPulsePlatform.providers.models.db.search import DbEquitySearchFetcher
from MarketPulsePlatform.providers.models.db.sector_performance import DbSectorPerformanceFetcher
from MarketPulsePlatform.providers.models.db.stock_list import DbStockListFetcher
from MarketPulsePlatform.providers.models.db.stock_ranking import DbStockRankingFetcher

db_provider = Provider(
    name="db",
    description="MarketPulse 중앙 DB — 배치가 적재한 시세 · 프로필 · 기관 13F · 뉴스 · 퀀트 · 산업 카탈로그",
    fetcher_dict={
        "IndexConstituents": DbIndexConstituentsFetcher,
        "StockList": DbStockListFetcher,
        "StockRanking": DbStockRankingFetcher,
        "InstitutionsList": DbInstitutionsListFetcher,
        "InstitutionalHoldings": DbInstitutionalHoldingsFetcher,
        "InstitutionsSummary": DbInstitutionsSummaryFetcher,
        "FundPerformance": DbFundPerformanceFetcher,
        "ResearchReports": DbResearchReportsFetcher,
        "FxRate": DbFxRateFetcher,
        "EquityQuote": DbEquityQuoteFetcher,
        "EquityInfo": DbEquityInfoFetcher,
        "CompanyRelations": DbCompanyRelationsFetcher,
        "SectorPerformance": DbSectorPerformanceFetcher,
        "NewsEvents": DbNewsEventsFetcher,
        "QuantSnapshot": DbQuantSnapshotFetcher,
        "EquityScreener": DbEquityScreenerFetcher,
        "EquitySearch": DbEquitySearchFetcher,
        "IndustryList": DbIndustryListFetcher,
        "IndustryDatasets": DbIndustryDatasetsFetcher,
        "IndustrySeries": DbIndustrySeriesFetcher,
        "IndustryData": DbIndustryDataFetcher,
        "IndustrySummary": DbIndustrySummaryFetcher,
        "IndustryCompanies": DbIndustryCompaniesFetcher,
    },
)
