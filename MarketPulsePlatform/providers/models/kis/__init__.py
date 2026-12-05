"""KIS provider — 한국투자증권 Open API (국내주식 실시간 순위).

키: kis_appkey · kis_appsecret (필수), kis_env (선택 — real 기본 · paper 모의). 환경 변수는 KIS_APPKEY · KIS_APPSECRET · KIS_ENV.
실시간 체결(WebSocket)은 조회가 아니라 스트림이라 여기 두지 않는다 — app.realtime 에 스트림 구조로 붙일 자리다 (아직 없다).
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.kis.stock_ranking import KisStockRankingFetcher

kis_provider = Provider(
    name="kis",
    description="한국투자증권(KIS) Open API — 국내주식 실시간 순위",
    website="https://apiportal.koreainvestment.com",
    credentials=["appkey", "appsecret", "env"],
    fetcher_dict={"StockRanking": KisStockRankingFetcher},
)
