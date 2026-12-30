"""DefiLlama 도우미 — 스테이블코인 응답 해석 (HTTP 없음).

공식 문서: https://defillama.com/docs/api (stablecoins)
"""
from datetime import datetime, timezone
from typing import Any

SUPPLY_URL = "https://stablecoins.llama.fi/stablecoincharts/all"
#: 계열 코드(연동 통화) → 이름
SERIES = {"USD": "달러 스테이블코인", "EUR": "유로 스테이블코인", "JPY": "엔 스테이블코인", "KRW": "원 스테이블코인"}


def series_rows(response: list[dict[str, Any]], symbols: list[str]) -> list[dict[str, Any]]:
    """응답 → Series 행 — 어느 통화에 연동했든 달러로 잰 유통액."""
    days = [(datetime.fromtimestamp(int(r["date"]), timezone.utc).date().isoformat(), r.get("totalCirculatingUSD") or {}) for r in response]
    return [{"date": day, "symbol": s, "name": SERIES[s], "value": value, "unit": "USD"}
            for s in symbols for day, amounts in days if (value := amounts.get(f"pegged{s}")) is not None]
