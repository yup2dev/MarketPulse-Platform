"""Kalshi 도우미 — FOMC 결정 시장의 호가를 확률로 (HTTP 없음).

공식 문서: https://docs.kalshi.com/api-reference/events/get-events
"""
from datetime import datetime, timedelta
from typing import Any

EVENTS_URL = "https://api.elections.kalshi.com/trade-api/v2/events"
EVENTS_PARAMS = {"series_ticker": "KXFEDDECISION", "status": "open", "with_nested_markets": "true", "limit": 50}


def meeting_day(stamp: str) -> str:
    """'2027-01-27T19:00:00Z' → '2027-01-27' — UTC 라 다섯 시간 당겨 미국 날짜로."""
    return (datetime.fromisoformat(stamp.replace("Z", "+00:00")) - timedelta(hours=5)).date().isoformat()


def odds_rows(response: dict[str, Any]) -> list[dict[str, Any]]:
    """회의마다 결과별 매수 · 매도 호가의 가운데 값을 합이 1 이 되게 나눈다. 호가가 하나도 없는 회의는 뺀다."""
    out = []
    for event in response.get("events") or []:
        markets = event.get("markets") or []
        prices = [(float(m["yes_bid_dollars"]) + float(m["yes_ask_dollars"])) / 2 for m in markets]
        if sum(prices) > 0:
            out += [{"meeting": meeting_day(event["strike_date"]), "outcome": m["ticker"].rsplit("-", 1)[-1],
                     "probability": p / sum(prices), "volume": float(m["volume_fp"])} for m, p in zip(markets, prices)]
    return out
