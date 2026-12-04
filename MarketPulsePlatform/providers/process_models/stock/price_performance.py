"""가공용 Data PricePerformance — 가격 이력에서 누적 수익률 · 일중 변동폭. 경로: /api/data/<원본 provider>/PricePerformance

원본: stock/price_history (yahoo — 사용자 PC 에서 받아 와도 가공은 서버에서)
"""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ProcessData
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData


# ── 가공 함수 — 순수 함수 (인자 이름으로 받는다) ─────────────
def cumulative_return(row: Any, rows: list[Any]) -> Optional[float]:
    """첫 유효 종가 대비 누적 수익률 (%)."""
    base = next((r.close for r in rows if r.close), None)
    if base is None or row.close is None:
        return None
    return round((row.close / base - 1) * 100, 4)


def intraday_range(row: Any) -> Optional[float]:
    """그 봉의 (고가 - 저가) / 저가 (%)."""
    if row.high is None or not row.low:
        return None
    return round((row.high - row.low) / row.low * 100, 4)


class PricePerformanceData(ProcessData):
    """종목 성과 — 누적 수익률 · 일중 변동폭"""

    __source__ = EquityHistoricalData
    __calc_dict__ = {
        "cumulative_return": cumulative_return,
        "intraday_range": intraday_range,
    }

    date: date_type = Field(description="봉 날짜")
    close: Optional[float] = Field(default=None, description="종가")
    cumulative_return: Optional[float] = Field(default=None, description="첫 유효 종가 대비 누적 수익률 (%)")
    intraday_range: Optional[float] = Field(default=None, description="(고가 - 저가) / 저가 (%)")
