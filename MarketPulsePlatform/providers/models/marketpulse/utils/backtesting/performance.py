"""성과 평가 (Backtesting) — 월 수익률 → 총수익 · CAGR · 변동성 · 샤프 · 소르티노 · 최대 낙폭.

연환산은 월 단위(√12). 샤프 · 소르티노는 무위험 수익률을 빼지 않은 값이다.
"""
from typing import Optional

import numpy as np
import pandas as pd


def stats(monthly: pd.Series) -> dict:
    r = monthly.dropna()
    n = len(r)
    if not n:
        return {}
    eq = (1 + r).cumprod()
    peak = eq.cummax()
    years = n / 12
    sd = r.std(ddof=1) if n > 1 else 0.0
    down = r[r < 0]
    dsd = float(np.sqrt((down ** 2).mean())) if len(down) else 0.0
    total = float(eq.iloc[-1] - 1)
    return {
        "totalReturn": total * 100,
        "cagr": (float(eq.iloc[-1]) ** (1 / years) - 1) * 100 if years > 0 and eq.iloc[-1] > 0 else None,
        "volatility": float(sd * np.sqrt(12) * 100) if n > 1 else None,
        "sharpe": float(r.mean() / sd * np.sqrt(12)) if sd > 0 else None,
        "sortino": float(r.mean() / dsd * np.sqrt(12)) if dsd > 0 else None,
        "maxDrawdown": float((eq / peak - 1).min() * 100),
    }


def win_rate(trades: list) -> Optional[float]:
    """수익으로 끝난 거래 비율 (%)."""
    return len([t for t in trades if t["returnPct"] > 0]) / len(trades) * 100 if trades else None


def avg_trade(trades: list) -> Optional[float]:
    return float(np.mean([t["returnPct"] for t in trades])) if trades else None
