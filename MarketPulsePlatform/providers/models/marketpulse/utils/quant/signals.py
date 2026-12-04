"""전략 점수 (Quant 시그널) — 전략 정의 → (월말 × 종목) 점수. 점수가 큰 종목이 매수 후보다.

    팩터 전략  고른 팩터 z-점수의 가중 평균
    ML 전략    배치가 계산한 표본 밖 확률(stack · avg · gbt · mlp · logit) 하나
    대상 전부  점수 없이 대상 종목 묶음 전부 (none)

점수는 그 달 말까지의 값(배치 적재)만 쓴다. 매수 · 매도 시점과 비용은 백테스트(services/backtesting)가 정한다.
"""
from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.factors import ML_NOT_LOADED, is_ml, signal


def basket_symbols(strategy: dict) -> Optional[List[str]]:
    b = strategy.get("basket")
    return [i["symbol"] for i in b["items"]] if b else None


def score(strategy: dict, panel: dict) -> pd.DataFrame:
    """종목 점수 (월말 × 종목). 대상 종목 묶음이 있으면 그 밖의 종목은 NaN — 순위에 들지 않는다."""
    if strategy.get("basket_id") and strategy.get("basket") is None:
        raise StrategyError("대상 종목 묶음이 지워졌어요 — 전략 설정에서 다시 골라 주세요")
    out = raw_score(strategy, panel)
    basket = basket_symbols(strategy)
    if basket is not None:
        keep = out.columns.isin(basket)
        if not keep.any():
            raise StrategyError("대상 종목 묶음의 종목이 패널에 없어요")
        out = out.copy()
        out.loc[:, ~keep] = np.nan
    return out


def raw_score(strategy: dict, panel: dict) -> pd.DataFrame:
    if strategy["score_kind"] == "none":
        return pd.DataFrame(1.0, index=panel["fwd_ret"].index, columns=panel["fwd_ret"].columns)
    if strategy["score_kind"] == "ml":
        out = panel[f"p_{strategy['model']}"]
        if not out.notna().any().any():
            raise StrategyError(ML_NOT_LOADED)
        return out
    weights = {f["factor_id"]: float(f["weight"]) for f in strategy["factors"] if float(f["weight"]) > 0}
    if not weights:
        raise StrategyError("팩터를 하나 이상 골라 주세요")
    mats = {f: signal(panel, f) for f in weights}
    num = sum(mats[f].fillna(0) * w for f, w in weights.items())
    have = sum(mats[f].notna() * w for f, w in weights.items())
    total = sum(weights.values())
    # 가중치의 절반 이상에 해당하는 팩터 값이 있는 종목만 점수를 준다
    out = (num / have.replace(0, np.nan)).where(have >= total / 2)
    # ML 을 섞었으면 ML 점수가 있는 달(표본 밖 구간)만 — 앞쪽 달이 팩터만으로 계산되지 않게
    for f in weights:
        if is_ml(f):
            out = out.where(mats[f].notna().any(axis=1), axis=0)
    return out


def uses_ml(strategy: dict) -> bool:
    return strategy["score_kind"] == "ml" or any(is_ml(f["factor_id"]) for f in strategy.get("factors") or [])


def strategy_weights(s: dict) -> Dict[str, float]:
    """팩터 전략의 비중(%) — 합이 100 이 되게. ML 전략은 빈 dict."""
    if s["score_kind"] != "factor":
        return {}
    w = {f["factor_id"]: float(f["weight"]) for f in s["factors"] if float(f["weight"]) > 0}
    total = sum(w.values()) or 1.0
    return {k: v / total * 100 for k, v in w.items()}
