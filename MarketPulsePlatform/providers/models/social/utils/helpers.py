"""소셜 도우미 — StockTwits · Reddit URL · 응답 → 글 행 (HTTP 없음).

  StockTwits  https://api.stocktwits.com/developers/docs/api#streams-symbol-docs
              GET /api/2/streams/symbol/{SYMBOL}.json → {"messages": [{"id", "body", "created_at", "user": {"username"},
                                                                      "entities": {"sentiment": {"basic": "Bullish" | "Bearish"}}}]}
  Reddit      https://github.com/reddit-archive/reddit/wiki/OAuth2 (client_credentials) · https://www.reddit.com/dev/api#GET_search
              POST /api/v1/access_token (Basic 인증, grant_type=client_credentials) → {"access_token"}
              GET  https://oauth.reddit.com/r/{sub}/search?q=&sort=new&restrict_sr=1 → {"data": {"children": [{"data": {…}}]}}
"""
import base64
from datetime import datetime, timezone
from typing import Any, Optional

STOCKTWITS_URL = "https://api.stocktwits.com/api/2/streams/symbol/{symbol}.json"
REDDIT_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
REDDIT_SEARCH_URL = "https://oauth.reddit.com/r/{sub}/search"
REDDIT_SUBS = ("stocks", "investing", "wallstreetbets")
USER_AGENT = "MarketPulse/1.0"


def stocktwits_rows(symbol: str, body: Any, limit: int) -> list[dict[str, Any]]:
    """StockTwits 스트림 → 글 행. 감성은 작성자가 단 표시(Bullish · Bearish)만."""
    out = []
    for msg in ((body or {}).get("messages") or [])[:limit]:
        basic = (((msg.get("entities") or {}).get("sentiment") or {}).get("basic") or "").lower()
        out.append({
            "symbol": symbol, "source": "stocktwits", "created_at": msg.get("created_at"), "text": msg.get("body") or "",
            "sentiment": basic if basic in ("bullish", "bearish") else None,
            "author": (msg.get("user") or {}).get("username"),
            "url": f"https://stocktwits.com/message/{msg['id']}" if msg.get("id") else None,
        })
    return out


def basic_auth(client_id: str, client_secret: str) -> str:
    """Authorization: Basic 헤더 값."""
    return "Basic " + base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()


def reddit_rows(symbol: str, sub: str, body: Any) -> list[dict[str, Any]]:
    """Reddit 검색 결과 → 글 행 (제목이 본문)."""
    out = []
    for child in ((body or {}).get("data") or {}).get("children") or []:
        d = child.get("data") or {}
        created: Optional[str] = None
        if d.get("created_utc"):
            created = datetime.fromtimestamp(float(d["created_utc"]), tz=timezone.utc).isoformat()
        out.append({
            "symbol": symbol, "source": "reddit", "created_at": created, "text": d.get("title") or "", "sentiment": None,
            "author": d.get("author"), "url": f"https://www.reddit.com{d['permalink']}" if d.get("permalink") else None,
            "subreddit": sub, "score": d.get("score"), "num_comments": d.get("num_comments"),
        })
    return out
