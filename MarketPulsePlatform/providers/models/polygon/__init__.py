"""Polygon.io provider — 미국 주식 뉴스 · 재무 EPS · 옵션 체인 · 공매도 잔고 · 기술 지표 · 호가 · 내부자 거래 (유료 키).

실시간 체결 스트림(WebSocket)은 조회가 아니라서 여기 두지 않는다 — app.realtime 에 붙일 자리 (아직 없다).
"""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.polygon.company_news import PolygonCompanyNewsFetcher
from MarketPulsePlatform.providers.models.polygon.historical_eps import PolygonHistoricalEpsFetcher
from MarketPulsePlatform.providers.models.polygon.insider_trading import PolygonInsiderTradingFetcher
from MarketPulsePlatform.providers.models.polygon.options_chains import PolygonOptionsChainsFetcher
from MarketPulsePlatform.providers.models.polygon.orderbook import PolygonOrderbookFetcher
from MarketPulsePlatform.providers.models.polygon.short_interest import PolygonEquityShortInterestFetcher
from MarketPulsePlatform.providers.models.polygon.technical_indicators import PolygonTechnicalIndicatorsFetcher

polygon_provider = Provider(
    name="polygon",
    description="Polygon.io — 미국 주식 뉴스 · 재무 · 옵션 · 공매도 · 기술 지표 · 호가",
    website="https://polygon.io",
    credentials=["api_key"],
    fetcher_dict={
        "CompanyNews": PolygonCompanyNewsFetcher,
        "HistoricalEps": PolygonHistoricalEpsFetcher,
        "InsiderTrading": PolygonInsiderTradingFetcher,
        "OptionsChains": PolygonOptionsChainsFetcher,
        "EquityShortInterest": PolygonEquityShortInterestFetcher,
        "TechnicalIndicators": PolygonTechnicalIndicatorsFetcher,
        "Orderbook": PolygonOrderbookFetcher,
    },
    cache_ttl=5 * 60,  # 뉴스 · 호가는 자주 바뀐다 — 실제 캐시는 CACHE_PROVIDERS 에 polygon 이 있을 때만
)
