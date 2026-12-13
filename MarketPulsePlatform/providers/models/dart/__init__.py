"""DART provider — 금융감독원 전자공시 OpenDART (국내 상장사 재무제표, 무료 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.dart.filings import DartCompanyFilingsFetcher
from MarketPulsePlatform.providers.models.dart.statements import (
    DartBalanceSheetFetcher, DartCashFlowFetcher, DartFinancialsFetcher, DartIncomeStatementFetcher,
)

dart_provider = Provider(
    name="dart",
    description="DART 전자공시 — 국내 상장사 재무제표 (손익 · 재무상태 · 현금흐름 · 비율, 연결 · 별도) · 공시 목록",
    website="https://opendart.fss.or.kr",
    credentials=["api_key"],
    fetcher_dict={
        "IncomeStatement": DartIncomeStatementFetcher,
        "BalanceSheet": DartBalanceSheetFetcher,
        "CashFlow": DartCashFlowFetcher,
        "Financials": DartFinancialsFetcher,
        "CompanyFilings": DartCompanyFilingsFetcher,
    },
    cache_ttl=6 * 60 * 60,  # 공시 단위로 바뀐다 — 실제 캐시는 CACHE_PROVIDERS 에 dart 가 있을 때만
)
