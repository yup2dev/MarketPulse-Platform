"""Tiingo 도우미 — URL · 봉 간격 · 응답 → 행 (HTTP 없음).

공식 문서: https://www.tiingo.com/documentation/end-of-day
  GET https://api.tiingo.com/tiingo/daily/{티커}/prices?startDate=&endDate=&resampleFreq=daily|weekly|monthly&token=
  → [{"date": "2026-11-28T00:00:00.000Z", "open", "high", "low", "close", "volume",
      "adjOpen", "adjHigh", "adjLow", "adjClose", "adjVolume", "divCash", "splitFactor"}]
  오류: 4xx + {"detail": "…"}
"""
from typing import Any

PRICES_URL = "https://api.tiingo.com/tiingo/daily/{symbol}/prices"
#: 표준 봉 간격 → resampleFreq
FREQUENCIES = {"1d": "daily", "1wk": "weekly", "1mo": "monthly"}


def price_rows(body: Any) -> list[dict[str, Any]]:
    rows = []
    for r in body if isinstance(body, list) else []:
        if not r.get("date"):
            continue
        volume = r.get("volume")
        rows.append({"date": str(r["date"])[:10], "open": r.get("open"), "high": r.get("high"), "low": r.get("low"),
                     "close": r.get("close"), "volume": int(volume) if isinstance(volume, (int, float)) else None,
                     "adj_close": r.get("adjClose"), "dividend": r.get("divCash"), "split_factor": r.get("splitFactor")})
    return sorted(rows, key=lambda r: r["date"])
