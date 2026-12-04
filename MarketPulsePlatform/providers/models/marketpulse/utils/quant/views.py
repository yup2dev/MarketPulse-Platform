"""전략 기준 보기 (Quant) — 퀀트 메인 · 대시보드의 팩터 성과(IC · 분위 · 롱숏)와 기준월 순위.

배치는 팩터 6개를 모두 쓴 합성만 계산해 둔다. 메인에서 전략을 고르면 그 전략 점수(팩터 가중합 또는
ML 확률)의 성과를 같은 패널(팩터 z · 다음 달 수익률)로 여기서 계산한다 — 학습은 없다. 계산법은 배치
(MarketpulseBatch/index_analyzer/quant/evaluate.py)와 같다: 순위 IC · 5분위 · 상위-하위 롱숏.

종목 이름은 provider 조회라 fetcher 가 profiles 함수로 넘겨준다 (서비스는 provider 를 모른다).
"""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from datetime import date
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import clean
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import overlay as ov
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.panel import load_panel
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.portfolio import ProfileLookup
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.signals import basket_symbols, score, strategy_weights, uses_ml
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.strategies import get_strategy, to_dict

CHART_MONTHS = 60
MIN_NAMES = 30
RANK_EXTRA = 10          # 순위 표에 매수 기준선 아래로 더 보여 줄 종목 수
_VIEW_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_VIEW_CACHE_SIZE = 32
# 메인을 열면 팩터 표 · 롱숏 곡선 · 분위가 같은 전략 보기를 한꺼번에 부른다 — 계산은 한 번만 (기다린 요청은 캐시)
_VIEW_LOCK = threading.Lock()


def _ranked_months(sc: pd.DataFrame, fwd: pd.DataFrame):
    for d in sc.index:
        s, f = sc.loc[d], fwd.loc[d]
        ok = s.notna() & f.notna()
        if ok.sum() >= MIN_NAMES:
            yield d, s[ok], f[ok]


def _annualized(m: pd.Series) -> Optional[float]:
    r = m.dropna()
    return float(((1 + r).prod() ** (12 / len(r)) - 1) * 100) if len(r) else None


def strategy_view(db: Session, user_id: str, universe: str, strategy_id: Optional[str]) -> Optional[dict]:
    """고른 전략 점수의 { strategy, row: 팩터 표 합성 줄, curve: {날짜: 롱숏 누적 %}, quantiles, spread }.
    패널이 없으면 None."""
    s = to_dict(get_strategy(db, strategy_id, user_id), user_id)
    if s["score_kind"] == "none":
        raise StrategyError("'대상 전부 보유' 전략은 종목 점수가 없어서 팩터 성과를 따로 그리지 않아요")
    basket = basket_symbols(s)
    if basket is not None and len(basket) < MIN_NAMES:
        raise StrategyError(f"대상 종목이 {len(basket)}개라 분위 · IC 를 계산하지 않아요 ({MIN_NAMES}개 이상일 때)")
    panel = load_panel(db, universe)
    if not panel:
        return None
    sig = json.dumps([s["score_kind"], s["model"], sorted((f["factor_id"], f["weight"]) for f in s["factors"]),
                      sorted(basket or [])])
    key = (universe, panel["version"], sig)
    hit = _VIEW_CACHE.get(key)
    if hit is not None:
        return {**hit, "strategy": s}
    with _VIEW_LOCK:
        hit = _VIEW_CACHE.get(key)
        if hit is None:
            hit = _compute_view(s, panel)
            _VIEW_CACHE[key] = hit
            while len(_VIEW_CACHE) > _VIEW_CACHE_SIZE:
                _VIEW_CACHE.popitem(last=False)
    return {**hit, "strategy": s}


def _compute_view(s: dict, panel: dict) -> dict:
    sc = score(s, panel)
    fwd = panel["fwd_ret"]
    ic, qrows = {}, {}
    for d, scd, f in _ranked_months(sc, fwd):
        ic[d] = scd.rank().corr(f.rank())
        group = pd.qcut(scd.rank(method="first"), 5, labels=False)
        qrows[d] = f.groupby(group).mean()
    ic = pd.Series(ic, dtype=float)
    q = pd.DataFrame(qrows).T.sort_index()
    ls = (q[q.columns.max()] - q[q.columns.min()]) if len(q) else pd.Series(dtype=float)
    sd = ls.dropna().std()
    if s["score_kind"] == "ml":
        model = panel["catalog"].model_names.get(s["model"], s["model"])
        title, desc = f"{model} 확률", "모델이 낸 다음 달 초과수익 확률"
    else:
        w = strategy_weights(s)
        title = "전략 합성"
        names = panel["catalog"].signal_names
        desc = " · ".join(f"{names.get(k, k)} {round(v)}%" for k, v in sorted(w.items(), key=lambda x: -x[1]))
    row = {
        "id": "composite", "name": title, "composite": True, "desc": desc,
        "ic": float(ic.mean()) if len(ic) else None,
        "icir": float(ic.mean() / ic.std() * np.sqrt(12)) if len(ic) > 1 and ic.std() else None,
        "hit": float((ic > 0).mean() * 100) if len(ic) else None,
        "ls_ann": _annualized(ls),
        "ls_sharpe": float(ls.mean() / sd * np.sqrt(12)) if len(ls.dropna()) > 2 and sd else None,
        "months": int(len(ic)),
    }
    recent = fwd.index[fwd.notna().sum(axis=1) > 0][-CHART_MONTHS:]
    cum = ((1 + ls.reindex(recent).fillna(0)).cumprod() - 1) * 100
    curve = {d.date().isoformat(): float(v) for d, v in cum.items()}
    cols = sorted(q.columns)
    quantiles = [
        {"q": f"Q{k + 1}" + (" 하위" if k == 0 else " 상위" if k == len(cols) - 1 else ""), "value": _annualized(q[c])}
        for k, c in enumerate(cols)
    ]
    spread = (quantiles[-1]["value"] or 0) - (quantiles[0]["value"] or 0) if quantiles else None
    return clean({"row": row, "curve": curve, "quantiles": quantiles, "spread": spread})


def ranking(db: Session, user_id: str, universe: str, strategy_id: Optional[str],
            as_of: Optional[date] = None, *, profiles: ProfileLookup) -> Tuple[List[dict], dict]:
    """기준월 순위 — 그달(점수가 있는 달)의 전략 점수 큰 순. 상위 top_n 에 매수 표시.
    as_of 를 비우면 패널 마지막 달(이번 달), 주면 그날 이전의 마지막 달. 지난달이면 행마다 실제 다음 달
    수익률(fwd)을, metadata 에 매수 종목 · 전체 평균(fwd_buy · fwd_all)을 붙인다 — 그때 이 순위대로 샀으면 어땠는지.
    (행, metadata). 패널이 없으면 ([], {loaded: False})."""
    s = to_dict(get_strategy(db, strategy_id, user_id), user_id)
    panel = load_panel(db, universe)
    if not panel:
        return [], {"loaded": False}
    sc_all = score(s, panel)
    close, fwd = panel["close"], panel["fwd_ret"]
    have = sc_all.index[sc_all.notna().sum(axis=1) > 0]
    if not len(have):
        return [], {"loaded": True}
    latest = have[-1]
    d = latest
    if as_of:
        before = have[have <= pd.Timestamp(as_of)]
        if not len(before):
            raise StrategyError(f"{have[0].strftime('%Y.%m')} 이전에는 이 전략 점수가 없어요"
                                + (" (ML 점수는 표본 밖 구간에만 있어요)" if uses_ml(s) else ""))
        d = before[-1]
    sc = sc_all.loc[d].dropna()
    sc = sc[close.loc[d].reindex(sc.index).notna()].sort_values(ascending=False)
    top_n = len(sc) if s["score_kind"] == "none" else int(s["top_n"])
    # 매크로 조건이 그달 꺼져 있으면 아무것도 사지 않는다 (현금)
    note, cash = None, False
    if s.get("overlay"):
        st, _ = ov.states(s["overlay"], panel, pd.DatetimeIndex([d]))
        if st[d] is False:
            cash, note = True, f"매크로 조건이 꺼져 있어 {'이번 달은' if d == latest else '이달은'} 현금이에요"
    nxt = fwd.loc[d].reindex(sc.index)
    realized = bool(nxt.notna().any())   # 다음 달이 지났나 (이번 달이면 아직 모른다)
    head = sc.iloc[: top_n + RANK_EXTRA]
    prof = profiles([str(c) for c in head.index])
    rows = [{
        "rank": i + 1, "symbol": sym, "name": getattr(prof.get(sym), "name", None),
        "score": float(v), "buy": i < top_n and not cash,
        "fwd": float(nxt[sym]) if realized and pd.notna(nxt[sym]) else None,
    } for i, (sym, v) in enumerate(head.items())]
    meta = {
        "loaded": True, "as_of": d.date().isoformat(), "latest": bool(d == latest),
        "first": have[0].date().isoformat(), "last": latest.date().isoformat(),
        "members": int(len(sc)), "top_n": top_n,
        "strategy_id": s["strategy_id"], "strategy": s["name"], "score_kind": s["score_kind"],
        **({"note": note} if note else {}),
    }
    if realized:
        meta["fwd_buy"] = 0.0 if cash else _mean(nxt.iloc[:top_n])
        meta["fwd_all"] = _mean(nxt)
    return clean(rows), meta


def _mean(v: pd.Series) -> Optional[float]:
    m = v.mean()
    return None if pd.isna(m) else float(m)
