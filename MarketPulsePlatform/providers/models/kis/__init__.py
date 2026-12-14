"""KIS provider — 한국투자증권 Open API.

사용자 PC exe (본인 키 — 서버로 보내지 않는다): EquityQuote(현재가) · EquityHistorical(일 · 주 · 월봉) · StockRisk(베타 · 변동성 …)
    · AccountBalance(잔고) · OrderPreview(주문 미리보기 — 보내지 않는다)
서버 (운영자 키 환경 변수가 있을 때만 — 운영 서버에는 KIS 키를 두지 않는다): StockRanking(실시간 순위)

키: kis_appkey · kis_appsecret (필수), kis_env (선택 — real 기본 · paper 모의). 서버 환경 변수는 KIS_APPKEY · KIS_APPSECRET · KIS_ENV.
계좌번호 kis_account 는 exe 의 키 저장소에만 둔다 (서버 키 목록에 없다).
실시간 체결(WebSocket)은 조회가 아니라 스트림이라 여기 두지 않는다 — app.realtime 에 스트림 구조로 붙일 자리다 (아직 없다).
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.kis.account_balance import KisAccountBalanceFetcher
from MarketPulsePlatform.providers.models.kis.equity_historical import KisEquityHistoricalFetcher
from MarketPulsePlatform.providers.models.kis.order_preview import KisOrderPreviewFetcher
from MarketPulsePlatform.providers.models.kis.quote import KisEquityQuoteFetcher
from MarketPulsePlatform.providers.models.kis.stock_ranking import KisStockRankingFetcher
from MarketPulsePlatform.providers.models.kis.stock_risk import KisStockRiskFetcher

kis_provider = Provider(
    name="kis",
    description="한국투자증권(KIS) Open API — 국내주식 시세 · 차트 · 위험 지표 · 내 계좌 잔고(로컬 Fetcher, 본인 키) · 순위",
    website="https://apiportal.koreainvestment.com",
    credentials=["appkey", "appsecret", "env"],
    fetcher_dict={
        "StockRanking": KisStockRankingFetcher,
        "EquityQuote": KisEquityQuoteFetcher,
        "EquityHistorical": KisEquityHistoricalFetcher,
        "StockRisk": KisStockRiskFetcher,
        "AccountBalance": KisAccountBalanceFetcher,
        "OrderPreview": KisOrderPreviewFetcher,
    },
)
