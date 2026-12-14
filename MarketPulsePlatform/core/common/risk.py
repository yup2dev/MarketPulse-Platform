"""위험 · 기술 지표 — 가격 이력(날짜, 종가)에서 계산하는 순수 함수. provider 와 상관없다 (kis · yahoo · db …).

위험 (종목 하나 · 벤치마크 하나)
    수익률          일간 단순수익률 r_t = P_t / P_{t-1} - 1
    연 환산         평균 × 252 (수익률), 표준편차 × √252 (변동성) — 거래일 기준
    베타 · 상관     벤치마크와 같은 날짜만 맞춰서: β = Cov(r_s, r_b) / Var(r_b)
    알파 (젠센)     (연수익률_s - rf) - β × (연수익률_b - rf)
    샤프            (연수익률 - rf) / 연변동성
    최대 낙폭       고점 대비 가장 깊은 하락 (%)

기술 지표 (가격 열 하나 → 같은 길이의 열, 앞쪽 데이터가 모자라면 None)
    sma · ema · rsi(와일더) · macd(12 · 26 · 9) · 볼린저(20, 2σ) · 이동 변동성
"""
import math
from datetime import date
from typing import Optional, Sequence

TRADING_DAYS = 252
Series = list[Optional[float]]


# ── 위험 ────────────────────────────────────────────────
def returns(closes: Sequence[float]) -> list[float]:
    return [b / a - 1 for a, b in zip(closes, closes[1:]) if a]


def aligned_returns(stock: dict[date, float], bench: dict[date, float]) -> tuple[list[float], list[float]]:
    """두 종가 사전에서 같은 날짜만 골라 일간 수익률 쌍으로."""
    days = sorted(d for d in stock.keys() & bench.keys() if stock[d] and bench[d])
    rs = [stock[b] / stock[a] - 1 for a, b in zip(days, days[1:])]
    rb = [bench[b] / bench[a] - 1 for a, b in zip(days, days[1:])]
    return rs, rb


def mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def stdev(xs: Sequence[float]) -> Optional[float]:
    """표본 표준편차 (n - 1)."""
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def beta_corr(rs: Sequence[float], rb: Sequence[float]) -> tuple[Optional[float], Optional[float]]:
    if len(rs) < 2 or len(rs) != len(rb):
        return None, None
    ms, mb = sum(rs) / len(rs), sum(rb) / len(rb)
    cov = sum((a - ms) * (b - mb) for a, b in zip(rs, rb)) / (len(rs) - 1)
    vs = sum((a - ms) ** 2 for a in rs) / (len(rs) - 1)
    vb = sum((b - mb) ** 2 for b in rb) / (len(rb) - 1)
    beta = cov / vb if vb > 0 else None
    corr = cov / math.sqrt(vs * vb) if vs > 0 and vb > 0 else None
    return beta, corr


def max_drawdown(closes: Sequence[float]) -> Optional[float]:
    """최대 낙폭 (%, 음수 또는 0)."""
    peak, worst = None, 0.0
    for c in closes:
        if not c:
            continue
        peak = c if peak is None or c > peak else peak
        worst = min(worst, c / peak - 1)
    return worst * 100 if peak is not None else None


def annual_return(rs: Sequence[float]) -> Optional[float]:
    m = mean(rs)
    return m * TRADING_DAYS if m is not None else None


def annual_vol(rs: Sequence[float]) -> Optional[float]:
    s = stdev(rs)
    return s * math.sqrt(TRADING_DAYS) if s is not None else None


def risk_metrics(stock: dict[date, float], bench: dict[date, float], risk_free: float = 0.0) -> dict[str, Optional[float]]:
    """종목 · 벤치마크 종가 사전 → 지표 (수익률 · 변동성 · 낙폭은 %). risk_free 는 연 % (예: 3.0)."""
    closes = [stock[d] for d in sorted(stock) if stock[d]]
    rs_all = returns(closes)
    rs, rb = aligned_returns(stock, bench)
    beta, corr = beta_corr(rs, rb)
    rf = risk_free / 100
    ann_s, ann_b, vol = annual_return(rs_all), annual_return(rb), annual_vol(rs_all)
    b_closes = [bench[d] for d in sorted(bench) if bench[d]]
    return {
        "observations": len(rs_all),
        "period_return": pct(closes[-1] / closes[0] - 1) if len(closes) >= 2 else None,
        "annual_return": pct(ann_s),
        "annual_volatility": pct(vol),
        "sharpe": round((ann_s - rf) / vol, 4) if ann_s is not None and vol else None,
        "beta": round(beta, 4) if beta is not None else None,
        "correlation": round(corr, 4) if corr is not None else None,
        "alpha": pct((ann_s - rf) - beta * (ann_b - rf)) if None not in (beta, ann_s, ann_b) else None,
        "max_drawdown": round(mdd, 4) if (mdd := max_drawdown(closes)) is not None else None,
        "benchmark_return": pct(b_closes[-1] / b_closes[0] - 1) if len(b_closes) >= 2 else None,
    }


def pct(v: Optional[float]) -> Optional[float]:
    return round(v * 100, 4) if v is not None else None


# ── 기술 지표 ────────────────────────────────────────────
def sma(xs: Sequence[Optional[float]], n: int) -> Series:
    out: Series = []
    for i in range(len(xs)):
        window = xs[max(0, i - n + 1): i + 1]
        out.append(sum(window) / n if i + 1 >= n and None not in window else None)   # type: ignore[arg-type]
    return out


def ema(xs: Sequence[Optional[float]], n: int) -> Series:
    """지수 이동평균 — 첫 n 개의 단순평균에서 시작한다."""
    out: Series = [None] * len(xs)
    k, prev, seen = 2 / (n + 1), None, []
    for i, x in enumerate(xs):
        if x is None:
            continue
        if prev is None:
            seen.append(x)
            if len(seen) == n:
                prev = sum(seen) / n
                out[i] = prev
            continue
        prev = x * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(xs: Sequence[Optional[float]], n: int = 14) -> Series:
    """와일더 RSI (0 ~ 100)."""
    out: Series = [None] * len(xs)
    gains: list[float] = []
    losses: list[float] = []
    avg_g = avg_l = None
    for i in range(1, len(xs)):
        a, b = xs[i - 1], xs[i]
        if a is None or b is None:
            continue
        ch = b - a
        g, l = max(ch, 0.0), max(-ch, 0.0)
        if avg_g is None:
            gains.append(g)
            losses.append(l)
            if len(gains) < n:
                continue
            avg_g, avg_l = sum(gains) / n, sum(losses) / n
        else:
            avg_g = (avg_g * (n - 1) + g) / n
            avg_l = (avg_l * (n - 1) + l) / n
        out[i] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    return out


def macd(xs: Sequence[Optional[float]], fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Series, Series, Series]:
    """(MACD 선, 시그널, 히스토그램)."""
    f, s = ema(xs, fast), ema(xs, slow)
    line: Series = [a - b if a is not None and b is not None else None for a, b in zip(f, s)]
    sig = ema(line, signal)
    hist: Series = [a - b if a is not None and b is not None else None for a, b in zip(line, sig)]
    return line, sig, hist


def bollinger(xs: Sequence[Optional[float]], n: int = 20, k: float = 2.0) -> tuple[Series, Series]:
    """(상단, 하단) — 모표준편차."""
    mid = sma(xs, n)
    up: Series = []
    lo: Series = []
    for i, m in enumerate(mid):
        if m is None:
            up.append(None)
            lo.append(None)
            continue
        window = xs[i - n + 1: i + 1]
        sd = math.sqrt(sum((x - m) ** 2 for x in window) / n)   # type: ignore[operator]
        up.append(m + k * sd)
        lo.append(m - k * sd)
    return up, lo


def rolling_vol(xs: Sequence[Optional[float]], n: int = 20) -> Series:
    """직전 n 개 일간 수익률의 연 환산 변동성 (%)."""
    rets: Series = [None] + [b / a - 1 if a and b is not None else None for a, b in zip(xs, xs[1:])]
    out: Series = []
    for i in range(len(xs)):
        window = rets[max(0, i - n + 1): i + 1]
        if i < n or None in window:
            out.append(None)
            continue
        sd = stdev(window)   # type: ignore[arg-type]
        out.append(sd * math.sqrt(TRADING_DAYS) * 100 if sd is not None else None)
    return out
