"""SEC provider — 미국 증권거래위원회 EDGAR (XBRL 재무제표: 손익 · 재무상태 · 현금흐름 · 여러 회사를 합친 테마, 무료, 키 없음)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.sec.statements import (
    SecBalanceSheetFetcher, SecCashFlowFetcher, SecFinancialsFetcher, SecIncomeStatementFetcher,
)
from MarketPulsePlatform.providers.models.sec.themes import SecThemeSeriesFetcher

sec_provider = Provider(
    name="sec",
    description="SEC EDGAR — 미국 상장사 XBRL 재무제표 (손익 · 재무상태 · 현금흐름)",
    website="https://www.sec.gov/edgar",
    fetcher_dict={
        "IncomeStatement": SecIncomeStatementFetcher,
        "BalanceSheet": SecBalanceSheetFetcher,
        "CashFlow": SecCashFlowFetcher,
        "Financials": SecFinancialsFetcher,
        "ThemeSeries": SecThemeSeriesFetcher,
    },
    cache_ttl=6 * 60 * 60,  # 분기마다 바뀐다 — 실제 캐시는 CACHE_PROVIDERS 에 sec 가 있을 때만
)
