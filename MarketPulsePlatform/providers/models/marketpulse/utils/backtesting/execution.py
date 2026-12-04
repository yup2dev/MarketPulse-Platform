"""주문 · 체결 모델 (Backtesting) — 리밸런싱 시점 · 회전율 · 거래비용 · 비중 표류 · 벤치마크 수익률.

체결은 월말 종가 기준이고 거래비용은 편도 bp × 회전율(바꾼 비중의 합)이다. 슬리피지 · 세금은 따로 두지 않는다
(거래비용 bp 에 포함해 고른다). 달 d 에 정한 보유는 d 의 다음 달 수익률(fwd_ret)을 먹는다 — 미래 값으로 고르지 않는다.
"""
from __future__ import annotations

from typing import Iterable, Type

import pandas as pd

from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.portfolio import MAX_COST_BPS

__all__ = ["MAX_COST_BPS", "cost_rate", "check_cost", "equal_weight_turnover", "weight_turnover",
           "drift", "is_rebalance", "month_after", "benchmark_returns"]


def cost_rate(cost_bps: float) -> float:
    """편도 거래비용 bp → 비율."""
    return cost_bps / 1e4


def check_cost(cost_bps: float, error: Type[StrategyError] = StrategyError) -> None:
    if not 0 <= cost_bps <= MAX_COST_BPS:
        raise error(f"거래비용은 0~{MAX_COST_BPS}bp 사이여야 해요")


def equal_weight_turnover(old: Iterable[str], new: Iterable[str]) -> float:
    """같은 비중 묶음을 바꿀 때 바뀐 몫 — 처음은 전부 산다(1), 그 뒤는 판 몫 + 산 몫."""
    old, new = set(old), set(new)
    if not old:
        return 1.0
    return len(old - new) / len(old) + len(new - old) / len(new)


def weight_turnover(target: pd.Series, current: pd.Series) -> float:
    """목표 비중으로 되돌릴 때 사고판 비중의 합."""
    return float((target - current).abs().sum())


def drift(weights: pd.Series, returns: pd.Series) -> pd.Series:
    """한 달 지난 비중 — 가격이 움직인 만큼 바뀐다 (현금 포함 합 1)."""
    total = 1 + float((weights * returns).sum())
    return (weights * (1 + returns)) / total if total > 0 else weights


def is_rebalance(code: str, i: int, d: pd.Timestamp) -> bool:
    """포트폴리오 리밸런싱 주기 — N 안 함 · M 월간 · Q 분기말 · Y 연말 (첫 달은 언제나 산다)."""
    if i == 0:
        return True
    return {"M": True, "Q": d.month in (3, 6, 9, 12), "Y": d.month == 12}.get(code, False)


def month_after(d: pd.Timestamp) -> pd.Timestamp:
    return (d + pd.offsets.BMonthEnd(1)).normalize()


def benchmark_returns(panel: dict, months: pd.DatetimeIndex, benchmark: str,
                      error: Type[StrategyError] = StrategyError) -> pd.Series:
    """벤치마크의 달별 다음 달 수익률. equal 은 유니버스 동일 비중 (전 종목 평균)."""
    fwd = panel["fwd_ret"]
    if benchmark == "equal":
        return fwd.mean(axis=1)
    b = panel["bench"].get(benchmark)
    if b is None:
        name = panel["catalog"].benchmark_names.get(benchmark, benchmark)
        raise error(f"{name} 지수가 아직 적재되지 않았어요 — 벤치마크를 '동일 비중'으로 바꿔 주세요")
    # 월말 거래일이 하루 다를 수 있어 달 단위로 맞춘다
    out = pd.Series(b.values, index=b.index.to_period("M")).reindex(months.to_period("M"))
    out.index = months
    return out
