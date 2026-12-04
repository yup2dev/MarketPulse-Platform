"""백테스트 엔진 (Backtesting) — 월별 패널을 시간 순서대로 재생해 전략 · 포트폴리오를 시뮬레이션한다.

    전략       리밸런싱마다 점수(services/quant/signals) 상위 top_n 종목을 같은 비중으로 (run_backtest)
    포트폴리오 목표 비중(services/quant/portfolio)으로 사서 주기마다 되돌린다 (run_portfolio)
    매크로 조건 켜진 달만 보유, 꺼진 달은 전부 현금 (services/quant/overlay)

실행 흐름 (아키텍처 12.7): 패널(과거 데이터) → 시그널 · 목표 비중 → 주문(회전율) → 체결 · 비용(execution)
→ 포트폴리오 갱신 → 성과(performance) → 결과(reports — 자산 곡선 · 거래 내역).

정확성 기준과 지금의 한계 (결과 note 에도 적는다):
  - 달 d 의 결정은 d 말까지의 값(점수 · 매크로 지표)으로 하고 d 의 다음 달 수익률을 먹는다 — 미래 값을 쓰지 않는다
  - 거래비용은 편도 bp × 회전율. 배당 · 분할은 배치가 적재한 수정 수익률에 들어 있다
  - 유니버스는 현재 구성종목이다 (생존 편향) — 상장폐지 등으로 수익률이 없는 달은 0%
  - 결과에 설정(config — 전략 · 벤치마크 · 비용 · 조건)을 실어 같은 조건으로 다시 돌릴 수 있게 한다

결과는 백테스트 결과 위젯(bt-run-*)이 그리는 실행 모양 { name, metrics, equity, trades, holdings } 이다.
"""
from __future__ import annotations

import hashlib
import json
import threading
import zlib
from collections import OrderedDict
from datetime import date
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import clean
from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting import execution as ex
from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting.performance import avg_trade, stats, win_rate
from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting.reports import equity_curve, last_close
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import overlay as ov
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import portfolio as qp
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import PortfolioError, StrategyError
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog as qc
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.panel import load_panel, panel_status
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.portfolio import ProfileLookup
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.signals import score, uses_ml
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.strategies import get_strategy, list_strategies, to_dict

MAX_COST_BPS = ex.MAX_COST_BPS
NOTE = "현재 구성종목 기준(생존 편향) · 보유 종목은 매달 같은 비중 · 상장폐지 등으로 수익률이 없는 달은 0%"


# ══ 결과 캐시 ════════════════════════════════════════════════════════════════════

class PackedCache:
    """결과를 압축한 JSON 으로 들고 있는 LRU — 꺼낼 때만 푼다.

    백테스트 결과 하나는 파이썬 객체로 ~2MB 인데(거래 내역 · 월말 자산의 float 하나하나가 객체), 압축 JSON 으로는
    ~0.2MB 다. 운영 서버(512MB)에서 결과를 여러 개 들고 있어도 부담이 없게 (2026-11-23 측정).
    값은 clean 을 거친 JSON 으로 옮길 수 있는 값만 넣는다.
    """

    def __init__(self, size: int):
        self.size = size
        self._d: "OrderedDict[str, bytes]" = OrderedDict()

    def get(self, key: str):
        blob = self._d.get(key)
        if blob is None:
            return None
        self._d.move_to_end(key)
        return json.loads(zlib.decompress(blob))

    def put(self, key: str, value) -> None:
        self._d[key] = zlib.compress(json.dumps(value, separators=(",", ":")).encode(), 1)
        self._d.move_to_end(key)
        while len(self._d) > self.size:
            self._d.popitem(last=False)

    def __contains__(self, key: str) -> bool:
        return key in self._d

    def __len__(self) -> int:
        return len(self._d)

    def nbytes(self) -> int:
        return sum(len(b) for b in self._d.values())

    def clear(self) -> None:
        self._d.clear()


_RESULT_CACHE = PackedCache(16)
_COMPARE_CACHE = PackedCache(4)     # 전략별 손익 — 성과 지표 · 월말 자산만
_PORTFOLIO_CACHE = PackedCache(8)
# 패널 읽기(quant/panel)와 같은 이유로 백테스트 계산도 한 번에 하나만 — 작은 운영 서버의 메모리 (2026-11-22 장애)
_BACKTEST_LOCK = threading.Lock()


def _months(fwd: pd.DataFrame, have: pd.Series, start: Optional[date], end: Optional[date]) -> pd.DatetimeIndex:
    months = fwd.index[have]
    if start:
        months = months[months >= pd.Timestamp(start)]
    if end:
        months = months[months <= pd.Timestamp(end)]
    return months


# ══ 전략 — 점수 상위 top_n 같은 비중 ═══════════════════════════════════════════════

def run_backtest(strategy: dict, panel: dict, start: Optional[date] = None, end: Optional[date] = None,
                 benchmark: str = "^GSPC", cost_bps: float = 10.0) -> dict:
    """strategy: quant.strategies.to_dict 모양. 결과 = { name, strategy_id, config, metrics, equity, trades, holdings }."""
    if benchmark not in panel["catalog"].benchmark_names:
        raise StrategyError(f"모르는 벤치마크예요: {benchmark}")
    ex.check_cost(cost_bps)

    sc = score(strategy, panel)
    fwd, close = panel["fwd_ret"], panel["close"]
    months = _months(fwd, fwd.notna().any(axis=1) & sc.notna().any(axis=1), start, end)
    if len(months) < 2:
        raise StrategyError("이 기간에는 계산할 달이 모자라요 — 기간을 넓혀 주세요"
                            + (" (ML 점수는 표본 밖 구간에만 있어요)" if uses_ml(strategy) else ""))

    overlay = strategy.get("overlay")
    states, values = ov.states(overlay, panel, months)
    if overlay:
        months = ov.evaluable(states, months)   # 지표 값이 모자란 앞쪽 달은 뺀다
        if len(months) < 2:
            raise StrategyError("매크로 조건을 계산할 수 있는 달이 모자라요 — 기간을 넓히거나 조건을 바꿔 주세요")

    top_n = int(strategy["top_n"])
    quarterly = strategy["rebalance"] == "Q"
    cost = ex.cost_rate(cost_bps)
    bench_fwd = ex.benchmark_returns(panel, months, benchmark)

    held: List[str] = []
    rets, costs, turnovers, exposure, switches = [], [], [], [], []
    spells: Dict[str, dict] = {}   # 지금 들고 있는 종목의 거래
    trades: List[dict] = []
    prev = None

    def close_spell(sym: str, d: pd.Timestamp) -> None:
        t = spells.pop(sym)
        trades.append({**t, "exitDate": d.date().isoformat(), "exitPrice": clean(close.at[d, sym]),
                       "returnPct": (t.pop("_growth") - 1) * 100, "open": False})

    for i, d in enumerate(months):
        on = bool(states[d])
        changed = prev is not None and on != prev
        if overlay and (prev is None or changed):
            switches.append(ov.switch(d, on, values, clean))
        prev = on
        if not on:
            # 조건이 꺼진 달 — 들고 있던 종목을 다 팔고 현금
            turnover = 1.0 if held else 0.0
            for sym in held:
                close_spell(sym, d)
            held = []
            rets.append(0.0)
            costs.append(turnover * cost)
            turnovers.append(turnover)
            exposure.append(0.0)
            continue
        rebalance = i == 0 or changed or not quarterly or d.month in (3, 6, 9, 12)
        turnover = 0.0
        if rebalance:
            s = sc.loc[d].dropna()
            s = s[close.loc[d].reindex(s.index).notna()]
            new = list(s.sort_values(ascending=False).index[:top_n])
            if new:
                old, new_set = set(held), set(new)
                turnover = ex.equal_weight_turnover(old, new_set)
                for sym in old - new_set:
                    close_spell(sym, d)
                for sym in new_set - old:
                    spells[sym] = {"symbol": sym, "entryDate": d.date().isoformat(),
                                   "entryPrice": clean(close.at[d, sym]), "bars": 0, "_growth": 1.0}
                held = new
        r_each = fwd.loc[d].reindex(held).fillna(0.0)
        for sym, r in r_each.items():
            spells[sym]["_growth"] *= 1 + float(r)
            spells[sym]["bars"] += 1
        rets.append(float(r_each.mean()) if len(held) else 0.0)
        costs.append(turnover * cost)
        turnovers.append(turnover)
        exposure.append(100.0 if held else 0.0)

    net = pd.Series(rets, index=months) - pd.Series(costs, index=months)
    bench_r = bench_fwd.reindex(months)
    equity, dates = equity_curve(months, net, bench_r, exposure)
    last = dates[-1].date().isoformat()
    end_close = last_close(close, months, dates)
    for sym, t in spells.items():
        trades.append({**{k: v for k, v in t.items() if k != "_growth"}, "exitDate": last,
                       "exitPrice": clean(end_close.get(sym)), "returnPct": (t["_growth"] - 1) * 100, "open": True})
    trades.sort(key=lambda t: (t["entryDate"], t["symbol"]))

    done = [t for t in trades if not t["open"]] or trades
    metrics = {
        **stats(net),
        "start": months[0].date().isoformat(), "end": last,
        "months": int(len(months)),
        "trades": len(trades),
        "winRate": win_rate(done),
        "avgTrade": avg_trade(done),
        "exposure": float(np.mean(exposure)),
        "timeInMarket": float(np.mean([x > 0 for x in exposure]) * 100) if overlay else None,
        "switches": len(switches) if overlay else None,
        "turnover": float(np.mean(turnovers[1:]) * 100) if len(turnovers) > 1 else None,
        "costTotal": float(sum(costs) * 100),
        "benchmark": {**stats(bench_r), "name": panel["catalog"].benchmark_names[benchmark]},
    }
    holdings = [{"symbol": s, "entryDate": t["entryDate"], "returnPct": (t["_growth"] - 1) * 100}
                for s, t in sorted(spells.items())]
    return clean({
        "strategy_id": strategy["strategy_id"],
        "name": strategy["name"],
        "config": {
            "score_kind": strategy["score_kind"], "model": strategy.get("model"),
            "factors": strategy["factors"], "top_n": top_n, "rebalance": strategy["rebalance"],
            "benchmark": benchmark, "cost_bps": cost_bps,
            "basket": (strategy.get("basket") or {}).get("name"),
            "overlay": overlay, "rules": [ov.rule_label(r, panel["catalog"].macro_names) for r in overlay["rules"]] if overlay else [],
        },
        "metrics": metrics,
        "equity": equity,
        "trades": trades,
        "holdings": holdings,
        "switches": switches,
        "overlayNow": ov.switch(months[-1], bool(states[months[-1]]), values, clean) if overlay else None,
        "note": NOTE + (" · " + ov.NOTE if overlay else ""),
    })


# ══ 포트폴리오 — 목표 비중 · 주기 리밸런싱 ═════════════════════════════════════════

def run_portfolio(p: dict, panel: dict, target: Dict[str, float], start: Optional[date] = None,
                  end: Optional[date] = None, benchmark: str = "^GSPC", cost_bps: Optional[float] = None) -> dict:
    """p: quant.portfolio.to_dict 모양 (+ overlay). target: 목표 비중 (quant.portfolio.target_weights)."""
    if benchmark not in panel["catalog"].benchmark_names:
        raise PortfolioError(f"모르는 벤치마크예요: {benchmark}")
    if not target:
        raise PortfolioError("담은 종목이 없어요 — 포트폴리오 설정에서 종목을 골라 주세요")
    cost = ex.cost_rate(p["cost_bps"] if cost_bps is None else cost_bps)
    fwd, close = panel["fwd_ret"], panel["close"]
    syms = list(target)
    months = _months(fwd, fwd[syms].notna().any(axis=1), start, end)
    if len(months) < 2:
        raise PortfolioError("이 기간에는 계산할 달이 모자라요 — 기간을 넓혀 주세요")
    bench_fwd = ex.benchmark_returns(panel, months, benchmark, PortfolioError)

    overlay = p.get("overlay")
    states, values = ov.states(overlay, panel, months)
    if overlay:
        months = ov.evaluable(states, months)   # 지표 값이 모자란 달은 뺀다
        if len(months) < 2:
            raise PortfolioError("매크로 조건을 계산할 수 있는 달이 모자라요 — 기간을 넓히거나 조건을 바꿔 주세요")

    tgt = pd.Series(target, dtype=float)
    w = pd.Series(0.0, index=tgt.index)       # 지금 비중 (주식만, 나머지는 현금)
    growth = pd.Series(1.0, index=tgt.index)
    rets, costs, turnovers, exposure, switches = [], [], [], [], []
    prev = None
    for i, d in enumerate(months):
        on = bool(states[d])
        changed = prev is not None and on != prev
        if on and (prev is None or changed or ex.is_rebalance(p["rebalance"], i, d)):
            turnover = ex.weight_turnover(tgt, w)
            w = tgt.copy()
        elif not on and (prev is None or changed):
            turnover = float(w.abs().sum())
            w = w * 0.0
        else:
            turnover = 0.0
        if overlay and (prev is None or changed):
            switches.append(ov.switch(d, on, values, clean))
        prev = on
        exposure.append(float(w.sum() * 100))
        r = fwd.loc[d].reindex(tgt.index).fillna(0.0)
        rets.append(float((w * r).sum()))
        costs.append(turnover * cost)
        turnovers.append(turnover)
        if on:
            growth *= 1 + r
        w = ex.drift(w, r)

    net = pd.Series(rets, index=months) - pd.Series(costs, index=months)
    bench_r = bench_fwd.reindex(months)
    equity, dates = equity_curve(months, net, bench_r, exposure)
    first, last = months[0].date().isoformat(), dates[-1].date().isoformat()
    end_close = last_close(close, months, dates)
    trades = [{
        "symbol": s, "entryDate": first, "entryPrice": clean(close.at[months[0], s]),
        "exitDate": last, "exitPrice": clean(end_close.get(s)), "bars": int(len(months)),
        "returnPct": (float(growth[s]) - 1) * 100, "open": True,
    } for s in syms]
    metrics = {
        **stats(net),
        "start": first, "end": last, "months": int(len(months)), "trades": len(trades),
        "winRate": win_rate(trades),
        "avgTrade": avg_trade(trades),
        # 평균 주식 비중 = 목표 비중 × 보유한 달의 비율 (조건이 없으면 목표 비중 그대로)
        "exposure": float(tgt.sum() * 100 * np.mean([x > 0 for x in exposure])),
        "timeInMarket": float(np.mean([x > 0 for x in exposure]) * 100) if overlay else None,
        "switches": len(switches) if overlay else None,
        "turnover": float(np.mean(turnovers[1:]) * 100) if len(turnovers) > 1 else None,
        "costTotal": float(sum(costs) * 100),
        "benchmark": {**stats(bench_r), "name": panel["catalog"].benchmark_names[benchmark]},
    }
    holdings = [{"symbol": s, "entryDate": first, "returnPct": (float(growth[s]) - 1) * 100,
                 "weight": float(w.get(s, 0) * 100)} for s in syms]
    return clean({
        "strategy_id": qp.PREFIX + p["portfolio_id"],
        "name": p["name"],
        "config": {
            "kind": "portfolio", "weighting": p["weighting"], "rebalance": p["rebalance"],
            "cash_pct": p["cash_pct"], "items": len(syms), "benchmark": benchmark,
            "cost_bps": cost * 1e4, "overlay": overlay,
            "rules": [ov.rule_label(r, panel["catalog"].macro_names) for r in overlay["rules"]] if overlay else [],
        },
        "metrics": metrics, "equity": equity, "trades": trades, "holdings": holdings,
        "switches": switches,
        # 지금(마지막 달 말) 판단 — 다음 달에 보유할지
        "overlayNow": ov.switch(months[-1], bool(states[months[-1]]), values, clean) if overlay else None,
        "note": qp.NOTE + (" · " + ov.NOTE if overlay else ""),
    })


# ══ 실행 · 캐시 ══════════════════════════════════════════════════════════════════

def run_strategy(db: Session, s: dict, panel: dict, start, end, benchmark: str, cost_bps: float,
                 profiles: ProfileLookup) -> dict:
    """전략 하나 계산. '대상 전부 보유'(none)는 종목 묶음의 비중 방식대로 — 포트폴리오 계산을 쓴다."""
    if s["score_kind"] != "none":
        return run_backtest(s, panel, start, end, benchmark, cost_bps)
    b = s.get("basket")
    if not b:
        raise StrategyError("대상 종목 묶음이 지워졌어요 — 전략 설정에서 다시 골라 주세요")
    rows, _ = qp.universe_members(db, b["universe"], profiles)
    target = qp.target_weights(b, {r["symbol"]: r for r in rows})
    p = {**b, "name": s["name"], "rebalance": s["rebalance"], "overlay": s.get("overlay")}
    out = run_portfolio(p, panel, target, start, end, benchmark, cost_bps)
    out["strategy_id"] = s["strategy_id"]
    out["config"] = {**out["config"], "score_kind": "none", "basket": b["name"], "top_n": len(target)}
    return out


def _run_key(s: dict, panel: dict, start, end, benchmark: str, cost_bps) -> str:
    src = json.dumps([s, panel["version"], str(start), str(end), benchmark, cost_bps], sort_keys=True, default=str)
    return hashlib.sha1(src.encode()).hexdigest()


def backtest(db: Session, user_id: str, strategy_id: Optional[str], start: Optional[date], end: Optional[date],
             benchmark: str, cost_bps: float, *, profiles: ProfileLookup) -> Tuple[Optional[dict], dict]:
    """(실행 결과 또는 None — 패널이 아직 없을 때, 패널 상태)."""
    s = to_dict(get_strategy(db, strategy_id, user_id), user_id)
    panel = load_panel(db, s["universe"])
    status = panel_status(panel)
    if not panel:
        return None, status
    key = _run_key(s, panel, start, end, benchmark, cost_bps)
    hit = _RESULT_CACHE.get(key)
    if hit is not None:
        return hit, status
    with _BACKTEST_LOCK:
        hit = _RESULT_CACHE.get(key)      # 같은 조건을 먼저 들어온 요청이 계산해 두었다
        if hit is not None:
            return hit, status
        result = run_strategy(db, s, panel, start, end, benchmark, cost_bps, profiles)
        _RESULT_CACHE.put(key, result)
    return result, status


def portfolio_backtest(db: Session, user_id: str, strategy_id: str, start: Optional[date], end: Optional[date],
                       benchmark: str, cost_bps: Optional[float], *,
                       profiles: ProfileLookup) -> Tuple[Optional[dict], dict]:
    """strategy_id = 'pf:<id>'. (실행 결과 또는 None — 패널이 아직 없을 때, 패널 상태)."""
    p = qp.to_dict(qp._own(db, user_id, strategy_id[len(qp.PREFIX):]))
    panel = load_panel(db, p["universe"])
    status = panel_status(panel)
    if not panel:
        return None, status
    key = _run_key(p, panel, start, end, benchmark, cost_bps)
    hit = _PORTFOLIO_CACHE.get(key)
    if hit is not None:
        return hit, status
    rows, _ = qp.universe_members(db, p["universe"], profiles)
    target = qp.target_weights(p, {r["symbol"]: r for r in rows})
    with _BACKTEST_LOCK:
        result = run_portfolio(p, panel, target, start, end, benchmark, cost_bps)
    _PORTFOLIO_CACHE.put(key, result)
    return result, status


COMPARE_MAX = 20   # 한 번에 비교하는 전략 수 (기본 제공 + 최근 고친 내 전략부터)


def compare(db: Session, user_id: str, start: Optional[date], end: Optional[date],
            benchmark: str, cost_bps: float, *, profiles: ProfileLookup) -> Tuple[List[dict], dict]:
    """같은 조건으로 전략마다 실행한 손익 — 전략별 손익 위젯이 고른 것만 그린다.

    전략마다 metrics · 월말 자산(equity)만 돌려준다 (거래 내역은 빼서 가볍게).
    고른 기간에 값이 없는 전략(예: ML 전략에 표본 밖 구간 이전 기간)은 빼고 note 에 적는다.

    메모리: 전략마다 전체 결과(거래 내역 포함)를 결과 캐시에 넣지 않는다 — 계산한 결과는 줄인 모양만 남기고 버린다.
    이미 결과 캐시에 있는 전략은 그걸 쓴다. 같은 조건의 비교는 통째로 비교 캐시에 (압축).
    """
    rows = list_strategies(db, user_id)[:COMPARE_MAX]
    panel = load_panel(db, qc.load(db).default_universe)
    status = panel_status(panel)
    if not status.get("loaded"):
        return [], status
    strategies = [to_dict(r, user_id) for r in rows]
    ckey = _run_key({"compare": strategies}, panel, start, end, benchmark, cost_bps)
    hit = _COMPARE_CACHE.get(ckey)
    if hit is not None:
        return hit["rows"], {**status, **hit["extra"]}
    out, skipped = [], []
    for r, s in zip(rows, strategies):
        key = _run_key(s, panel, start, end, benchmark, cost_bps)
        res = _RESULT_CACHE.get(key)
        if res is None:
            try:
                with _BACKTEST_LOCK:
                    res = run_strategy(db, s, panel, start, end, benchmark, cost_bps, profiles)
            except StrategyError:
                skipped.append(r.name)
                continue
        out.append({
            "strategy_id": res["strategy_id"], "name": res["name"],
            "builtin": r.user_id is None, "score_kind": r.score_kind,
            "metrics": res["metrics"], "equity": res["equity"],
        })
        del res
    extra = {"skipped": skipped} if skipped else {}
    _COMPARE_CACHE.put(ckey, {"rows": out, "extra": extra})
    return out, {**status, **extra}


def catalog(cat: qc.QuantCatalog) -> dict:
    """백테스트 선택지 — 벤치마크 · 거래비용 상한."""
    return {"benchmarks": [{"id": b.id, "name": b.name} for b in cat.benchmarks], "max_cost_bps": MAX_COST_BPS}
