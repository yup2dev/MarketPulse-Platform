"""소셜 provider — StockTwits · Reddit 의 종목 글 (StockTwits 는 키 없음, Reddit 은 선택 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.social.stock_sentiment import SocialStockSentimentFetcher

social_provider = Provider(
    name="social",
    description="소셜 감성 — StockTwits · Reddit 종목 글",
    website="https://stocktwits.com",
    credentials=["reddit_client_id", "reddit_client_secret"],   # 선택 — 없으면 StockTwits 만
    fetcher_dict={"StockSentiment": SocialStockSentimentFetcher},
)
