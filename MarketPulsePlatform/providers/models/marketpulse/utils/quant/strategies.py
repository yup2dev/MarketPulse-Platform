"""전략 정의 (Quant) — 전략(user_quant_strategies) 행 · 검증. 기본 제공 전략은 user_id 가 없는 행이다.

전략 = 대상 종목(유니버스 전체 또는 내 포트폴리오 묶음) · 점수 규칙(팩터 · ML · 대상 전부 보유) ·
보유 종목 수 · 리밸런싱 주기 · 매크로 조건. 점수 계산은 signals.py, 과거 시뮬레이션은 services/backtesting.
"""
from __future__ import annotations

import json
import uuid
from typing import Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.schema import UserQuantStrategy, UserQuantStrategyFactor
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog as qc
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import factors as fx
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.catalog import QuantCatalog
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import overlay as ov
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError

SCORE_KINDS = {"factor": "팩터 조합", "ml": "ML 모델", "none": "대상 전부 보유"}
REBALANCE = {"M": "월간", "Q": "분기"}

MAX_PER_USER = 50
TOP_N_RANGE = (5, 100)

__all__ = ["StrategyError", "SCORE_KINDS", "REBALANCE", "default_strategy", "to_dict",
           "list_strategies", "get_strategy", "create_strategy", "update_strategy", "delete_strategy", "catalog"]


def default_strategy(db: Session) -> Optional[str]:
    """기본 전략 — 켜진 기본 제공 전략(user_id NULL) 중 sort_seq 가 가장 앞인 것."""
    row = (db.query(UserQuantStrategy.strategy_id)
           .filter(UserQuantStrategy.user_id.is_(None), UserQuantStrategy.use_yn == "Y")
           .order_by(UserQuantStrategy.sort_seq, UserQuantStrategy.strategy_id).first())
    return row[0] if row else None


def to_dict(s: UserQuantStrategy, user_id: Optional[str] = None) -> dict:
    return {
        "strategy_id": s.strategy_id,
        "name": s.name,
        "description": s.description,
        "universe": s.universe,
        "score_kind": s.score_kind,
        "model": s.model,
        "factors": [{"factor_id": f.factor_id, "weight": f.weight} for f in s.factors],
        "top_n": s.top_n,
        "rebalance": s.rebalance,
        "basket_id": s.basket_id,
        "basket": _basket_dict(s.basket),
        "overlay": json.loads(s.overlay) if s.overlay else None,
        "builtin": s.user_id is None,
        "editable": s.user_id is not None and s.user_id == user_id,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _basket_dict(b) -> Optional[dict]:
    """대상 종목 묶음(user_quant_portfolios) — 계산 · 캐시 키에 쓰는 모양 (portfolio.to_dict 와 같은 키)."""
    if b is None:
        return None
    return {
        "portfolio_id": b.portfolio_id, "name": b.name, "universe": b.universe, "weighting": b.weighting,
        "cash_pct": b.cash_pct, "rebalance": b.rebalance, "cost_bps": b.cost_bps,
        "items": [{"symbol": i.stk_cd, "weight": i.weight} for i in b.items],
    }


def list_strategies(db: Session, user_id: str) -> List[UserQuantStrategy]:
    """기본 제공(순서대로) → 내 전략(최근 고친 것부터)."""
    rows = (
        db.query(UserQuantStrategy)
        .filter(UserQuantStrategy.use_yn == "Y")
        .filter((UserQuantStrategy.user_id.is_(None)) | (UserQuantStrategy.user_id == user_id))
        .all()
    )
    builtin = sorted([r for r in rows if r.user_id is None], key=lambda r: r.sort_seq)
    mine = sorted([r for r in rows if r.user_id is not None], key=lambda r: r.updated_at or r.created_at, reverse=True)
    return builtin + mine


def get_strategy(db: Session, strategy_id: Optional[str], user_id: str) -> UserQuantStrategy:
    """내가 볼 수 있는 전략 하나 (기본 제공 또는 내 것). 비우면 첫 기본 제공."""
    sid = strategy_id or default_strategy(db)
    row = db.query(UserQuantStrategy).filter(UserQuantStrategy.strategy_id == sid).first()
    if not row or row.use_yn != "Y" or (row.user_id is not None and row.user_id != user_id):
        raise LookupError(f"전략을 찾을 수 없어요: {sid}")
    return row


def _validate(body: dict, cat: QuantCatalog) -> dict:
    name = str(body.get("name") or "").strip()
    if not name or len(name) > 100:
        raise StrategyError("전략 이름은 1~100자로 적어 주세요")
    kind = body.get("score_kind")
    if kind not in SCORE_KINDS:
        raise StrategyError("점수 종류는 factor · ml · none 중 하나여야 해요")
    basket_id = body.get("basket_id") or None
    if kind == "none" and not basket_id:
        raise StrategyError("'대상 전부 보유'는 대상 종목 묶음(내 포트폴리오)을 골라야 해요")
    try:
        top_n = int(body.get("top_n") or 30)
    except (TypeError, ValueError):
        raise StrategyError("보유 종목 수는 숫자여야 해요")
    if not TOP_N_RANGE[0] <= top_n <= TOP_N_RANGE[1]:
        raise StrategyError(f"보유 종목 수는 {TOP_N_RANGE[0]}~{TOP_N_RANGE[1]} 사이여야 해요")
    rebalance = body.get("rebalance") or "M"
    if rebalance not in REBALANCE:
        raise StrategyError("리밸런싱은 M(월간) 또는 Q(분기)예요")

    factors: Dict[str, float] = {}
    model = None
    if kind == "factor":
        for f in body.get("factors") or []:
            fid = f.get("factor_id")
            if fid not in cat.signal_ids:
                raise StrategyError(f"모르는 팩터예요: {fid}")
            try:
                w = float(f.get("weight", 1))
            except (TypeError, ValueError):
                raise StrategyError(f"{fid} 가중치는 숫자여야 해요")
            if w < 0 or w > 10:
                raise StrategyError("가중치는 0~10 사이여야 해요")
            if w > 0:
                factors[fid] = w
        if not factors:
            raise StrategyError("팩터를 하나 이상 골라 주세요")
    elif kind == "ml":
        model = body.get("model") or (cat.model_ids[0] if cat.model_ids else None)
        if model not in cat.model_ids:
            raise StrategyError(f"모르는 모델이에요: {model}")

    desc = (str(body.get("description") or "").strip() or None)
    if desc and len(desc) > 300:
        raise StrategyError("설명은 300자 이하로 적어 주세요")
    universe = body.get("universe") or cat.default_universe
    if universe not in cat.universe_names:
        raise StrategyError(f"모르는 유니버스예요: {universe}")
    return {"name": name, "description": desc, "universe": universe, "score_kind": kind, "model": model,
            "top_n": top_n, "rebalance": rebalance, "factors": factors,
            "basket_id": basket_id, "overlay": ov.validate(body.get("overlay"), cat.macro_ids)}


def _check_basket(db: Session, user_id: str, basket_id: Optional[str]) -> None:
    """대상 종목 묶음은 내 포트폴리오여야 한다."""
    if not basket_id:
        return
    from MarketPulsePlatform.providers.models.marketpulse.utils.schema import UserQuantPortfolio
    b = db.query(UserQuantPortfolio).filter(UserQuantPortfolio.portfolio_id == basket_id).first()
    if not b or b.user_id != user_id:
        raise StrategyError("대상 종목 묶음을 찾을 수 없어요 — 포트폴리오 설정에서 만든 내 포트폴리오를 골라 주세요")
    if not b.items:
        raise StrategyError(f"'{b.name}' 에 담은 종목이 없어요")


def _apply(row: UserQuantStrategy, v: dict) -> None:
    row.name, row.description, row.universe = v["name"], v["description"], v["universe"]
    row.score_kind, row.model = v["score_kind"], v["model"]
    row.top_n, row.rebalance = v["top_n"], v["rebalance"]
    row.basket_id = v["basket_id"]
    row.overlay = json.dumps(v["overlay"], ensure_ascii=False) if v["overlay"] else None
    row.factors = [UserQuantStrategyFactor(factor_id=f, weight=w) for f, w in v["factors"].items()]


def create_strategy(db: Session, user_id: str, body: dict) -> UserQuantStrategy:
    v = _validate(body, qc.load(db))
    _check_basket(db, user_id, v["basket_id"])
    count = db.query(func.count(UserQuantStrategy.strategy_id)).filter(UserQuantStrategy.user_id == user_id).scalar()
    if count >= MAX_PER_USER:
        raise StrategyError(f"전략은 {MAX_PER_USER}개까지 만들 수 있어요 — 안 쓰는 전략을 지워 주세요")
    row = UserQuantStrategy(strategy_id=str(uuid.uuid4()), user_id=user_id)
    _apply(row, v)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _own(db: Session, strategy_id: str, user_id: str) -> UserQuantStrategy:
    row = db.query(UserQuantStrategy).filter(UserQuantStrategy.strategy_id == strategy_id).first()
    if not row:
        raise LookupError("전략을 찾을 수 없어요")
    if row.user_id is None:
        raise PermissionError("기본 제공 전략은 고칠 수 없어요 — 복제해서 고쳐 주세요")
    if row.user_id != user_id:
        raise LookupError("전략을 찾을 수 없어요")
    return row


def update_strategy(db: Session, user_id: str, strategy_id: str, body: dict) -> UserQuantStrategy:
    row = _own(db, strategy_id, user_id)
    v = _validate(body, qc.load(db))
    _check_basket(db, user_id, v["basket_id"])
    _apply(row, v)
    db.commit()
    db.refresh(row)
    return row


def delete_strategy(db: Session, user_id: str, strategy_id: str) -> None:
    row = _own(db, strategy_id, user_id)
    db.delete(row)
    db.commit()


def catalog(cat: QuantCatalog) -> dict:
    """편집 화면이 쓸 전략 선택지 — 점수 재료 · 리밸런싱 · 보유 종목 수 · 점수 종류 · 매크로 조건.
    (벤치마크 · 거래비용 상한은 백테스트 선택지 — services/backtesting/engine.catalog)"""
    return {
        **fx.catalog(cat),
        "rebalance": [{"id": k, "name": v} for k, v in REBALANCE.items()],
        "top_n": list(TOP_N_RANGE),
        "score_kinds": [{"id": k, "name": v} for k, v in SCORE_KINDS.items()],
        **ov.catalog(cat),
    }
