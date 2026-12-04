"""소셜 감성 — StockTwits 스트림 + Reddit 검색 (r/stocks · r/investing · r/wallstreetbets).

받아 오기: StockTwits 는 키 없이, Reddit 은 키(social_reddit_client_id · social_reddit_client_secret)가 있을 때만.
          한 출처가 실패하거나 Reddit 키가 없으면 그 출처만 빼고 경고로 남긴다. 결과는 출처별 글 행을 이은 것.
"""
from typing import Any, Optional

from pydantic import Field

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import MpError, add_warning
from MarketPulsePlatform.core.standard_models.stock_sentiment import StockSentimentData, StockSentimentQueryParams
from MarketPulsePlatform.providers.models.social.utils.helpers import (
    REDDIT_SEARCH_URL, REDDIT_SUBS, REDDIT_TOKEN_URL, STOCKTWITS_URL, USER_AGENT, basic_auth, reddit_rows, stocktwits_rows,
)


class SocialStockSentimentQueryParams(StockSentimentQueryParams):
    """Social Stock Sentiment Query."""


class SocialStockSentimentData(StockSentimentData):
    """Social Stock Sentiment Data."""

    subreddit: Optional[str] = Field(default=None, description="Reddit 게시판")
    score: Optional[int] = Field(default=None, description="Reddit 점수 (추천 - 비추천)")
    num_comments: Optional[int] = Field(default=None, description="Reddit 댓글 수")


class SocialStockSentimentFetcher(ApiFetcher[SocialStockSentimentQueryParams, list[SocialStockSentimentData]]):
    """Social Stock Sentiment Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> SocialStockSentimentQueryParams:
        return SocialStockSentimentQueryParams(**params)

    @staticmethod
    async def aextract_data(query: SocialStockSentimentQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        symbol = query.symbol.upper()
        rows: list[dict[str, Any]] = []
        try:
            body = await http.amake_json_request(STOCKTWITS_URL.format(symbol=symbol), headers={"User-Agent": USER_AGENT}, timeout=10)
            rows += stocktwits_rows(symbol, body, query.limit)
        except (MpError, OSError) as exc:
            add_warning(f"StockTwits 를 받지 못했습니다: {exc}")

        creds = credentials or {}
        client_id, secret = creds.get("social_reddit_client_id"), creds.get("social_reddit_client_secret")
        if not (client_id and secret):
            add_warning("Reddit 키(social_reddit_client_id · social_reddit_client_secret)가 없어 Reddit 은 뺐습니다.")
            return rows
        try:
            token = await http.amake_json_request(
                REDDIT_TOKEN_URL, method="POST", form_body={"grant_type": "client_credentials"},
                headers={"Authorization": basic_auth(client_id, secret), "User-Agent": USER_AGENT}, timeout=10,
            )
            headers = {"Authorization": f"bearer {(token or {}).get('access_token', '')}", "User-Agent": USER_AGENT}
            for sub in REDDIT_SUBS:
                body = await http.amake_json_request(
                    REDDIT_SEARCH_URL.format(sub=sub), headers=headers, timeout=10,
                    params={"q": symbol, "sort": "new", "limit": query.limit, "restrict_sr": 1},
                )
                rows += reddit_rows(symbol, sub, body)
        except (MpError, OSError) as exc:
            add_warning(f"Reddit 을 받지 못했습니다: {exc}")
        return rows

    @staticmethod
    def transform_data(query: SocialStockSentimentQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[SocialStockSentimentData]:
        return [SocialStockSentimentData.model_validate(d) for d in data]
