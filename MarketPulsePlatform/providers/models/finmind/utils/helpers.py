"""FinMind 도우미 — 종목 코드 검사 · 월 매출 응답 해석 (HTTP 없음).

공식 문서: https://finmind.github.io/tutor/TaiwanMarket/Fundamental/#taiwanstockmonthrevenue
"""
from typing import Any

from MarketPulsePlatform.core.common import UpstreamError

DATA_URL = "https://api.finmindtrade.com/api/v4/data"
DATASET = "TaiwanStockMonthRevenue"
MAX_SYMBOLS = 10
#: 자주 보는 종목 이름 — 응답에는 이름이 없다
NAMES = {"2330": "TSMC", "2317": "폭스콘", "2382": "콴타", "3231": "위스트론", "2454": "미디어텍", "6669": "위윈"}


def split_symbols(value: Any) -> list[str]:
    """'2330, 2317' → ['2330', '2317'] — 대만 종목 번호 네 자리 이상."""
    symbols = list(dict.fromkeys(s.strip() for s in str(value or "").split(",") if s.strip()))
    if not symbols or len(symbols) > MAX_SYMBOLS or not all(s.isdigit() and 4 <= len(s) <= 6 for s in symbols):
        raise ValueError(f"대만 종목 번호를 쉼표로 {MAX_SYMBOLS}개까지 적어 주세요 (예: 2330,2317)")
    return symbols


def revenue_rows(response: dict[str, Any], symbol: str) -> list[dict[str, Any]]:
    """응답 → Series 행. 응답의 date 는 발표 달이라 매출이 난 달(revenue_year · revenue_month)을 쓴다."""
    if response.get("status") != 200:
        raise UpstreamError(f"FinMind 오류: {response.get('msg')}", provider="finmind")
    return [{"date": f"{r['revenue_year']}-{r['revenue_month']:02d}-01", "symbol": symbol, "name": NAMES.get(symbol, symbol),
             "value": r["revenue"], "unit": "TWD"} for r in response.get("data") or []]
