"""Yahoo Finance provider — 서버에서 부르면 막히므로 사용자 PC 의 Fetcher(exe)가 받아 온다 (target=local).

키 없음. 결과는 사용자 PC 에서 받은 것이라 서버 캐시 대상이 아니다.
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.yahoo.calendar import YahooCompanyCalendarFetcher
from MarketPulsePlatform.providers.models.yahoo.dividends import YahooHistoricalDividendsFetcher
from MarketPulsePlatform.providers.models.yahoo.estimates import YahooEquityEstimatesFetcher
from MarketPulsePlatform.providers.models.yahoo.filings import YahooCompanyFilingsFetcher
from MarketPulsePlatform.providers.models.yahoo.holders import YahooEquityHoldersFetcher
from MarketPulsePlatform.providers.models.yahoo.insider import YahooInsiderHoldersFetcher, YahooInsiderTradingFetcher, YahooInsiderTradingSummaryFetcher
from MarketPulsePlatform.providers.models.yahoo.key_metrics import YahooKeyMetricsFetcher
from MarketPulsePlatform.providers.models.yahoo.management import YahooCompanyManagementFetcher
from MarketPulsePlatform.providers.models.yahoo.peers import YahooEquityPeersFetcher
from MarketPulsePlatform.providers.models.yahoo.equity_historical import YahooEquityHistoricalFetcher
from MarketPulsePlatform.providers.models.yahoo.profile import YahooEquityInfoFetcher
from MarketPulsePlatform.providers.models.yahoo.quote import YahooEquityQuoteFetcher
from MarketPulsePlatform.providers.models.yahoo.splits import YahooHistoricalSplitsFetcher
from MarketPulsePlatform.providers.models.yahoo.statements import YahooBalanceSheetFetcher, YahooCashFlowFetcher, YahooFinancialsFetcher, YahooIncomeStatementFetcher

yahoo_provider = Provider(
    name="yahoo",
    description="Yahoo Finance (사용자 PC 의 Fetcher 로 조회)",
    website="https://finance.yahoo.com",
    fetcher_dict={
        "EquityHistorical": YahooEquityHistoricalFetcher,
        "EquityQuote": YahooEquityQuoteFetcher,
        "EquityInfo": YahooEquityInfoFetcher,
        "KeyMetrics": YahooKeyMetricsFetcher,
        "HistoricalDividends": YahooHistoricalDividendsFetcher,
        "HistoricalSplits": YahooHistoricalSplitsFetcher,
        "IncomeStatement": YahooIncomeStatementFetcher,
        "BalanceSheet": YahooBalanceSheetFetcher,
        "CashFlow": YahooCashFlowFetcher,
        "Financials": YahooFinancialsFetcher,
        "EquityHolders": YahooEquityHoldersFetcher,
        "CompanyCalendar": YahooCompanyCalendarFetcher,
        "CompanyFilings": YahooCompanyFilingsFetcher,
        "EquityEstimates": YahooEquityEstimatesFetcher,
        "CompanyManagement": YahooCompanyManagementFetcher,
        "InsiderTrading": YahooInsiderTradingFetcher,
        "InsiderTradingSummary": YahooInsiderTradingSummaryFetcher,
        "InsiderHolders": YahooInsiderHoldersFetcher,
        "EquityPeers": YahooEquityPeersFetcher,
    },
)
