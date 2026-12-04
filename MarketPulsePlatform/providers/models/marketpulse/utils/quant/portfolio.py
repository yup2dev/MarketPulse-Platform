"""퀀트 포트폴리오 (Quant 포트폴리오 구성) — 유니버스 안에서 직접 고른 종목 · 목표 비중 · 리밸런싱 주기.

전략(strategies.py)은 '종목 점수 규칙' 이고, 포트폴리오는 '무엇을 얼마나 담을지' 를 사용자가 정한다.
여기는 정의(user_quant_portfolios 행)와 목표 비중 계산까지다. 목표 비중으로 사서 주기마다 되돌리는 과거 시뮬레이션은
services/backtesting/engine.run_portfolio — 결과는 /api/strategies/result?strategy=pf:<id> 로 보인다.

    비중 방식  equal 동일 · manual 직접 입력(%) · mcap 시가총액(종목 프로필의 지금 값) · invvol 역변동성(최근 12개월)
    현금       manual 이 아니면 cash_pct, manual 이면 100 - 입력 합계 — 수익률 0
포트폴리오는 종목 묶음과 비중만 정한다. 매크로 조건(언제 보유할지)은 전략에 붙는다 — 대상 종목을 이 묶음으로 한
'점수 없음(전부 보유)' 전략이 run_portfolio 로 계산된다.

종목 프로필(이름 · 섹터 · 시가총액)은 provider 조회라 command 가 profiles 함수로 넘겨준다 (서비스는 provider 를 모른다).
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Mapping, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.schema import UserQuantPortfolio, UserQuantPortfolioItem
from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import clean
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog as qc
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import PortfolioError
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.panel import load_panel, sector_name

# 종목 코드들 → {코드: 프로필(name · sector · market_cap 속성)}
ProfileLookup = Callable[[Iterable[str]], Mapping[str, Any]]

PREFIX = "pf:"                       # /api/strategies/result?strategy=pf:<id>
WEIGHTING = {"equal": "동일 비중", "manual": "직접 입력", "mcap": "시가총액", "invvol": "역변동성"}
REBALANCE = {"N": "안 함", "M": "월간", "Q": "분기", "Y": "연 1회"}
COSTS = [5, 10, 25]
MAX_COST_BPS = 100                   # 편도 거래비용 상한 (bp) — 포트폴리오 설정 · 백테스트 요청이 같이 쓴다
MAX_PER_USER = 30
MAX_ITEMS = 200
MAX_CASH = 50
VOL_MONTHS = 12
NOTE = "고른 종목 · 목표 비중 그대로 · 리밸런싱 사이에는 가격에 따라 비중이 움직여요 · 수익률이 없는 달은 0%"


# ══ 정의 (DB 행) ═════════════════════════════════════════════════════════════════

def to_dict(p: UserQuantPortfolio) -> dict:
    return {
        "portfolio_id": p.portfolio_id,
        "strategy_id": PREFIX + p.portfolio_id,
        "name": p.name,
        "universe": p.universe,
        "weighting": p.weighting,
        "cash_pct": p.cash_pct,
        "rebalance": p.rebalance,
        "cost_bps": p.cost_bps,
        "items": [{"symbol": i.stk_cd, "weight": i.weight} for i in p.items],
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def list_portfolios(db: Session, user_id: str) -> List[UserQuantPortfolio]:
    return (db.query(UserQuantPortfolio).filter(UserQuantPortfolio.user_id == user_id)
            .order_by(UserQuantPortfolio.created_at, UserQuantPortfolio.name).all())


def _own(db: Session, user_id: str, portfolio_id: str) -> UserQuantPortfolio:
    row = db.query(UserQuantPortfolio).filter(UserQuantPortfolio.portfolio_id == portfolio_id).first()
    if not row or row.user_id != user_id:
        raise LookupError(f"포트폴리오를 찾을 수 없어요: {portfolio_id}")
    return row


def _validate(body: dict, cat: qc.QuantCatalog) -> dict:
    name = (body.get("name") or "").strip()
    if not name:
        raise PortfolioError("이름을 넣어 주세요")
    universe = body.get("universe") or cat.default_universe
    if universe not in cat.universe_names:
        raise PortfolioError(f"모르는 유니버스예요: {universe}")
    weighting = body.get("weighting") or "equal"
    if weighting not in WEIGHTING:
        raise PortfolioError(f"모르는 비중 방식이에요: {weighting}")
    rebalance = body.get("rebalance") or "Q"
    if rebalance not in REBALANCE:
        raise PortfolioError(f"모르는 리밸런싱 주기예요: {rebalance}")
    cost = float(body.get("cost_bps") if body.get("cost_bps") is not None else 10)
    if not 0 <= cost <= MAX_COST_BPS:
        raise PortfolioError(f"거래비용은 0~{MAX_COST_BPS}bp 사이여야 해요")
    cash = float(body.get("cash_pct") or 0)
    if not 0 <= cash <= MAX_CASH:
        raise PortfolioError(f"현금 비중은 0~{MAX_CASH}% 사이여야 해요")
    items, seen = [], set()
    for it in body.get("items") or []:
        sym = str(it.get("symbol") or "").strip().upper()
        if not sym or sym in seen:
            continue
        seen.add(sym)
        w = it.get("weight")
        w = None if w is None else float(w)
        if w is not None and not 0 <= w <= 100:
            raise PortfolioError(f"{sym} 비중은 0~100% 사이여야 해요")
        items.append((sym, w))
    if len(items) > MAX_ITEMS:
        raise PortfolioError(f"종목은 {MAX_ITEMS}개까지 담을 수 있어요")
    if weighting == "manual" and sum(w or 0 for _, w in items) > 100.05:
        raise PortfolioError("비중 합계가 100%를 넘어요")
    return {"name": name[:100], "universe": universe, "weighting": weighting, "rebalance": rebalance,
            "cost_bps": cost, "cash_pct": cash, "items": items}


def _apply(row: UserQuantPortfolio, v: dict) -> None:
    for k in ("name", "universe", "weighting", "rebalance", "cost_bps", "cash_pct"):
        setattr(row, k, v[k])
    row.items = [UserQuantPortfolioItem(stk_cd=s, seq=i, weight=w) for i, (s, w) in enumerate(v["items"])]


def create_portfolio(db: Session, user_id: str, body: dict) -> UserQuantPortfolio:
    v = _validate(body, qc.load(db))
    if db.query(UserQuantPortfolio).filter(UserQuantPortfolio.user_id == user_id).count() >= MAX_PER_USER:
        raise PortfolioError(f"포트폴리오는 {MAX_PER_USER}개까지 만들 수 있어요")
    row = UserQuantPortfolio(user_id=user_id)
    _apply(row, v)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_portfolio(db: Session, user_id: str, portfolio_id: str, body: dict) -> UserQuantPortfolio:
    row = _own(db, user_id, portfolio_id)
    v = _validate(body, qc.load(db))
    row.items = []          # 자식 행을 먼저 지워야 같은 (portfolio, 종목) 키를 다시 넣을 수 있다
    db.flush()
    _apply(row, v)
    db.commit()
    db.refresh(row)
    return row


def delete_portfolio(db: Session, user_id: str, portfolio_id: str) -> None:
    from MarketPulsePlatform.providers.models.marketpulse.utils.schema import UserQuantStrategy
    row = _own(db, user_id, portfolio_id)
    used = [s.name for s in db.query(UserQuantStrategy).filter(UserQuantStrategy.basket_id == portfolio_id)]
    if used:
        raise PortfolioError(f"이 종목 묶음을 대상으로 쓰는 전략이 있어요: {', '.join(used)} — 전략을 먼저 바꾸거나 지워 주세요")
    db.delete(row)
    db.commit()


# ══ 유니버스 종목 (고르기 목록 · 비중 계산 재료) ═══════════════════════════════════════

def _vol(close: pd.DataFrame) -> pd.Series:
    """최근 VOL_MONTHS 개월 월 수익률의 연환산 변동성 — 종목별."""
    r = close.iloc[-(VOL_MONTHS + 1):].pct_change(fill_method=None).iloc[1:]
    return r.std(ddof=1) * np.sqrt(12)


def universe_members(db: Session, universe: str, profiles: ProfileLookup) -> Tuple[List[dict], dict]:
    """패널 마지막 달에 종가가 있는 종목 — { symbol, name, sector, mcap(억 달러 아님: 원 값), vol }."""
    cat = qc.load(db)
    if universe not in cat.universe_names:
        raise PortfolioError(f"모르는 유니버스예요: {universe}")
    panel = load_panel(db, universe)
    if not panel:
        return [], {"loaded": False, "universes": cat.universe_list()}
    close = panel["close"]
    have = close.index[close.notna().any(axis=1)]
    last = close.loc[have[-1]]
    syms = list(last.dropna().index)
    vol = _vol(close)
    prof = profiles(syms)
    rows = []
    for s in syms:
        p = prof.get(s)
        rows.append({
            "symbol": s,
            "name": getattr(p, "name", None) or s,
            "sector": sector_name(getattr(p, "sector", None)),
            "mcap": p.market_cap if p is not None else None,
            "vol": float(vol.get(s)) if pd.notna(vol.get(s)) else None,
        })
    rows.sort(key=lambda r: (-(r["mcap"] or 0), r["symbol"]))
    return clean(rows), {
        "loaded": True, "as_of": have[-1].date().isoformat(), "members": len(rows),
        "macro": [m for m in cat.macro_ids if m in panel["bench_close"]],
        "universes": cat.universe_list(),
    }


def target_weights(p: dict, members: Dict[str, dict]) -> Dict[str, float]:
    """목표 비중 (0~1, 합 = 1 - 현금). 유니버스에 없는 종목은 뺀다. 화면(PortfolioSettings)과 같은 규칙."""
    picks = [it for it in p["items"] if it["symbol"] in members]
    if not picks:
        return {}
    if p["weighting"] == "manual":
        return {it["symbol"]: max(0.0, float(it["weight"] or 0)) / 100 for it in picks}
    cash = min(MAX_CASH, max(0.0, float(p["cash_pct"] or 0))) / 100

    def raw(sym):
        m = members[sym]
        if p["weighting"] == "mcap":
            return m.get("mcap") or 0.0
        if p["weighting"] == "invvol":
            return 1 / m["vol"] if m.get("vol") else 0.0
        return 1.0

    vals = {it["symbol"]: raw(it["symbol"]) for it in picks}
    total = sum(vals.values())
    if total <= 0:   # 시가총액 · 변동성을 모르면 동일 비중으로
        vals = {k: 1.0 for k in vals}
        total = float(len(vals))
    return {k: v / total * (1 - cash) for k, v in vals.items()}


def catalog(cat: qc.QuantCatalog) -> dict:
    return {
        "weighting": [{"id": k, "name": v} for k, v in WEIGHTING.items()],
        "rebalance": [{"id": k, "name": v} for k, v in REBALANCE.items()],
        "costs": COSTS,
        "universes": cat.universe_list(),
        "max_cash": MAX_CASH,
    }
