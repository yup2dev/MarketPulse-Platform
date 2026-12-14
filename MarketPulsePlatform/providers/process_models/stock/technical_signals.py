"""가공용 Data TechnicalSignals — 가격 이력에 기술 지표를 붙인다. 경로: /api/data/<원본 provider>/TechnicalSignals

원본: EquityHistorical (kis · yahoo …) — 사용자 PC 에서 받아 와도 가공은 서버에서.
지표: 이동평균(20 · 60) · RSI(14, 와일더) · MACD(12 · 26 · 9) · 볼린저(20, 2σ) · 20일 변동성(연 %) · 일간 수익률
계산은 core.common.risk — 날짜 순으로 한 번 계산해 행마다 꺼낸다 (원본 순서가 최신부터여도 같은 값).
"""
from datetime import date as date_type
from typing import Any, Callable, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ProcessData
from MarketPulsePlatform.core.common import risk
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData

#: 마지막으로 계산한 (원본 행 목록, {칸: {날짜: 값}}) — apply 는 같은 목록으로 칸 × 행 번 부른다
_last: list[Any] = [None, {}]


def _columns(rows: list[Any]) -> dict[str, dict[Any, Optional[float]]]:
    if _last[0] is rows:
        return _last[1]
    ordered = sorted((r for r in rows if r.date is not None), key=lambda r: r.date)
    dates = [r.date for r in ordered]
    closes = [r.close for r in ordered]
    line, signal, hist = risk.macd(closes)
    upper, lower = risk.bollinger(closes)
    ret: list[Optional[float]] = [None] + [(b / a - 1) * 100 if a and b is not None else None for a, b in zip(closes, closes[1:])]
    cols = {"sma20": risk.sma(closes, 20), "sma60": risk.sma(closes, 60), "rsi14": risk.rsi(closes, 14),
            "macd": line, "macd_signal": signal, "macd_hist": hist, "bb_upper": upper, "bb_lower": lower,
            "volatility20": risk.rolling_vol(closes, 20), "return_1d": ret}
    out = {name: {d: (round(v, 4) if v is not None else None) for d, v in zip(dates, values)} for name, values in cols.items()}
    _last[0], _last[1] = rows, out
    return out


def _col(name: str) -> Callable[[Any, list[Any]], Optional[float]]:
    def calc(row: Any, rows: list[Any]) -> Optional[float]:
        return _columns(rows)[name].get(row.date)

    calc.__name__ = name
    return calc


class TechnicalSignalsData(ProcessData):
    """기술 지표 — 이동평균 · RSI · MACD · 볼린저 · 변동성"""

    __source__ = EquityHistoricalData
    __calc_dict__ = {name: _col(name) for name in (
        "sma20", "sma60", "rsi14", "macd", "macd_signal", "macd_hist", "bb_upper", "bb_lower", "volatility20", "return_1d")}

    date: date_type = Field(description="봉 날짜")
    close: Optional[float] = Field(default=None, description="종가")
    volume: Optional[int] = Field(default=None, description="거래량")
    return_1d: Optional[float] = Field(default=None, description="직전 봉 대비 수익률 (%)")
    sma20: Optional[float] = Field(default=None, description="20봉 이동평균")
    sma60: Optional[float] = Field(default=None, description="60봉 이동평균")
    rsi14: Optional[float] = Field(default=None, description="RSI 14 (0~100, 70 과매수 · 30 과매도)")
    macd: Optional[float] = Field(default=None, description="MACD 선 (EMA12 - EMA26)")
    macd_signal: Optional[float] = Field(default=None, description="MACD 시그널 (EMA9)")
    macd_hist: Optional[float] = Field(default=None, description="MACD 히스토그램")
    bb_upper: Optional[float] = Field(default=None, description="볼린저 상단 (20, 2σ)")
    bb_lower: Optional[float] = Field(default=None, description="볼린저 하단 (20, 2σ)")
    volatility20: Optional[float] = Field(default=None, description="20봉 변동성 (연 환산 %)")
