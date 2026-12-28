"""MarketPulse provider — 이 서버가 계산하는 값 (외부 데이터 소스 없음, 키 없음).

  BacktestResult · BacktestCompare   적재된 월별 패널로 전략 · 포트폴리오 백테스트 (로그인 필요, DB)
  QuantDataset · QuantRanking        퀀트 대시보드 — 적재된 산출물 · 전략 기준 합성 · 기준월 순위 (로그인 필요, DB)
  Portfolio*                         내 포트폴리오 — 거래로 계산한 요약 · 보유 · 비중 · 성과 · 거래 목록 (로그인 필요, DB)
  Server*                            서버 부하 · 메모리 · 요청 성능 (관리자 전용, 프로세스 메모리)
  Batch*                             로컬 배치의 작업 · 실행 기록 · 적재 테이블 기준일 (관리자 전용, DB)

쓰기(전략 · 포트폴리오 · 백테스트 항목 저장, 캐시 비우기)는 provider 가 아니라 app/api 의 경로다.
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.marketpulse.backtest import (
    MarketpulseBacktestCompareFetcher, MarketpulseBacktestResultFetcher,
)
from MarketPulsePlatform.providers.models.marketpulse.batch_monitor import (
    MarketpulseBatchJobsFetcher, MarketpulseBatchRunsFetcher, MarketpulseBatchSummaryFetcher,
)
from MarketPulsePlatform.providers.models.marketpulse.portfolio import (
    MarketpulsePortfolioAllocationFetcher, MarketpulsePortfolioHoldingsFetcher, MarketpulsePortfolioPerformanceFetcher,
    MarketpulsePortfolioSummaryFetcher, MarketpulsePortfolioTransactionsFetcher,
)
from MarketPulsePlatform.providers.models.marketpulse.quant_dashboard import (
    MarketpulseQuantDatasetFetcher, MarketpulseQuantRankingFetcher,
)
from MarketPulsePlatform.providers.models.marketpulse.server_monitor import (
    MarketpulseServerEndpointsFetcher, MarketpulseServerRequestsFetcher, MarketpulseServerSummaryFetcher,
    MarketpulseServerSystemFetcher, MarketpulseServerTrafficFetcher,
)

marketpulse_provider = Provider(
    name="marketpulse",
    description="MarketPulse 서버가 계산하는 값 — 백테스트 · 내 포트폴리오 · 운영 모니터링 · 배치 모니터링",
    fetcher_dict={
        "BacktestResult": MarketpulseBacktestResultFetcher,
        "BacktestCompare": MarketpulseBacktestCompareFetcher,
        "QuantDataset": MarketpulseQuantDatasetFetcher,
        "QuantRanking": MarketpulseQuantRankingFetcher,
        "PortfolioSummary": MarketpulsePortfolioSummaryFetcher,
        "PortfolioHoldings": MarketpulsePortfolioHoldingsFetcher,
        "PortfolioAllocation": MarketpulsePortfolioAllocationFetcher,
        "PortfolioPerformance": MarketpulsePortfolioPerformanceFetcher,
        "PortfolioTransactions": MarketpulsePortfolioTransactionsFetcher,
        "ServerSummary": MarketpulseServerSummaryFetcher,
        "ServerSystem": MarketpulseServerSystemFetcher,
        "ServerTraffic": MarketpulseServerTrafficFetcher,
        "ServerEndpoints": MarketpulseServerEndpointsFetcher,
        "ServerRequests": MarketpulseServerRequestsFetcher,
        "BatchSummary": MarketpulseBatchSummaryFetcher,
        "BatchJobs": MarketpulseBatchJobsFetcher,
        "BatchRuns": MarketpulseBatchRunsFetcher,
    },
)
