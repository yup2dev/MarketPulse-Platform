"""OFR 도우미 — 금융 스트레스 지수 CSV 해석 (HTTP 없음).

원문: https://www.financialresearch.gov/financial-stress-index/
"""
import csv
import io
from typing import Any

from MarketPulsePlatform.core.common import UpstreamError

FILE_URL = "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv"
#: 계열 코드 → (이름, CSV 머리글). FSI 가 전체, 나머지는 기여도
SERIES = {
    "FSI": ("금융 스트레스", "OFR FSI"), "CREDIT": ("신용", "Credit"), "EQUITY": ("주식 밸류에이션", "Equity valuation"),
    "SAFE": ("안전 자산", "Safe assets"), "FUNDING": ("자금 조달", "Funding"), "VOLATILITY": ("변동성", "Volatility"),
}


def series_rows(text: str, symbols: list[str]) -> list[dict[str, Any]]:
    """CSV → Series 행 (빈 칸은 뺀다)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    missing = [SERIES[s][1] for s in symbols if not rows or SERIES[s][1] not in rows[0]]
    if missing:
        raise UpstreamError(f"OFR 파일에 없는 칸: {', '.join(missing)}", provider="ofr")
    return [{"date": r["Date"], "symbol": s, "name": SERIES[s][0], "value": float(r[SERIES[s][1]]), "unit": "지수"}
            for s in symbols for r in rows if r[SERIES[s][1]]]
