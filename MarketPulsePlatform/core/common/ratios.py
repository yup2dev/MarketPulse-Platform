"""재무비율 — 표준 Financials 행(세로형: period_ending · line_item · value · statement)에서 기간마다 비율을 계산한다.

provider 와 상관없이 같은 계정 이름(Revenue · Net Income · Total Equity …)을 쓰는 재무제표면 된다 (sec · dart).
비율 행은 statement = "ratios", 단위 %.

    분자 / 분모 × 100          — 같은 기간 끝의 두 계정
    분기(quarter)의 ROE · ROA  — 분기 순이익 × 4 (연 환산)
    매출 성장률                 — 1년 전 같은 기간 끝(연간 = 바로 앞 기간 · 분기 = 4분기 앞) 대비
"""
from datetime import date
from typing import Any, Optional

#: (비율 이름, 분자 계정, 분모 계정, 분기면 연 환산?)
RATIOS: list[tuple[str, str, str, bool]] = [
    ("Gross Margin", "Gross Profit", "Revenue", False),
    ("Operating Margin", "Operating Income", "Revenue", False),
    ("Net Margin", "Net Income", "Revenue", False),
    ("ROE", "Net Income", "Total Equity", True),
    ("ROA", "Net Income", "Total Assets", True),
    ("Debt to Equity", "Total Liabilities", "Total Equity", False),
    ("Current Ratio", "Total Current Assets", "Total Current Liabilities", False),
    ("FCF Margin", "Free Cash Flow", "Revenue", False),
]
GROWTH = ("Revenue Growth", "Revenue")
RATIO_NAMES = [r[0] for r in RATIOS] + [GROWTH[0]]


def _year_before(end: date) -> date:
    try:
        return end.replace(year=end.year - 1)
    except ValueError:   # 2/29
        return end.replace(year=end.year - 1, day=28)


def _end(v: Any) -> Optional[date]:
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def ratio_rows(rows: list[dict[str, Any]], period: str = "annual", extra: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """재무제표 행 → 비율 행 (계정이 없는 기간은 건너뛴다). extra 는 행마다 붙일 칸 (symbol 등).

    순서 = 비율 순 → 기간 최근 순. 분모가 0 이하면 (자본 잠식 등) 그 기간은 비운다.
    """
    values: dict[str, dict[date, float]] = {}
    first: dict[date, dict[str, Any]] = {}
    for r in rows:
        end = _end(r.get("period_ending"))
        if end is None or r.get("value") is None or r.get("statement") == "ratios":
            continue
        values.setdefault(r["line_item"], {}).setdefault(end, float(r["value"]))
        first.setdefault(end, r)
    ends = sorted(first, reverse=True)
    out: list[dict[str, Any]] = []

    def put(name: str, end: date, value: float) -> None:
        base = first[end]
        out.append({**(extra or {}), "symbol": base.get("symbol"), "statement": "ratios", "period_ending": base.get("period_ending"),
                    "line_item": name, "value": round(value, 2), "unit": "%",
                    **{k: base[k] for k in ("fiscal_year", "fiscal_period") if k in base}})

    for name, num, den, annualize in RATIOS:
        for end in ends:
            n, d = values.get(num, {}).get(end), values.get(den, {}).get(end)
            if n is None or d is None or d <= 0:
                continue
            put(name, end, n * (4 if annualize and period == "quarter" else 1) / d * 100)
    name, line = GROWTH
    revenue = values.get(line, {})
    for end in ends:
        now = revenue.get(end)
        then = revenue.get(_year_before(end))
        if then is None:   # 월말이 어긋나는 결산(2/28 · 2/29) — 같은 해 · 같은 달 끝
            then = next((v for e, v in revenue.items() if e.year == end.year - 1 and e.month == end.month), None)
        if now is None or not then or then <= 0:
            continue
        put(name, end, (now / then - 1) * 100)
    return out
