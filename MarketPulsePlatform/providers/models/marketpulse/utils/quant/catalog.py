"""퀀트 기준 정보 (Quant) — quant_factor_catalog 행: 팩터 · ML 모델 · 매크로 지표 · 벤치마크 · 유니버스.

코드에 목록을 두지 않는다 — DB 에 직접 적재하고, 더하거나 끄는 것도 행으로 한다.
팩터 key 는 패널(mbs_in_quant_panel)의 열, 모델 key 는 p_<key> 열이다 — 패널에 열이 없는 행은 건너뛴다.
ML 점수 신호는 모델마다 'ml_<모델>' 이다 (factors.ML_PREFIX). 벤치마크 'equal' 은 유니버스 동일 비중 (패널에서 계산).

패널을 읽을 때 함께 읽어 panel["catalog"] 에 둔다 — 패널을 받은 계산은 거기서 이름 · 종류를 꺼낸다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_IN_QUANT_PANEL, QuantFactorCatalog

ML_PREFIX = "ml_"
ML_DESC = "모델이 낸 다음 달 초과수익 확률 (달마다 z-점수)"


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    desc: Optional[str] = None
    sub: Optional[str] = None


@dataclass(frozen=True)
class QuantCatalog:
    factors: Tuple[Item, ...] = ()
    models: Tuple[Item, ...] = ()
    macro: Tuple[Item, ...] = ()
    benchmarks: Tuple[Item, ...] = ()
    universes: Tuple[Item, ...] = ()

    @property
    def factor_ids(self) -> List[str]:
        return [f.id for f in self.factors]

    @property
    def model_ids(self) -> List[str]:
        return [m.id for m in self.models]

    @property
    def ml_signals(self) -> List[Item]:
        return [Item(f"{ML_PREFIX}{m.id}", m.name, ML_DESC) for m in self.models]

    @property
    def signal_ids(self) -> List[str]:
        return self.factor_ids + [s.id for s in self.ml_signals]

    @property
    def signal_names(self) -> Dict[str, str]:
        return {s.id: s.name for s in (*self.factors, *self.ml_signals)}

    @property
    def model_names(self) -> Dict[str, str]:
        return {m.id: m.name for m in self.models}

    @property
    def macro_ids(self) -> List[str]:
        return [m.id for m in self.macro]

    @property
    def macro_names(self) -> Dict[str, str]:
        return {m.id: m.name for m in self.macro}

    @property
    def macro_kinds(self) -> Dict[str, str]:
        return {m.id: m.sub or "price" for m in self.macro}

    @property
    def benchmark_names(self) -> Dict[str, str]:
        return {b.id: b.name for b in self.benchmarks}

    @property
    def universe_names(self) -> Dict[str, str]:
        return {u.id: u.name for u in self.universes}

    @property
    def default_universe(self) -> Optional[str]:
        return self.universes[0].id if self.universes else None

    @property
    def default_benchmark(self) -> Optional[str]:
        return self.benchmarks[0].id if self.benchmarks else None

    def fingerprint(self) -> tuple:
        """패널 캐시 키에 넣는다 — 행이 바뀌면 패널을 다시 읽는다 (panel["catalog"] 도 새 값이 된다)."""
        return self.factors, self.models, self.macro, self.benchmarks, self.universes

    def universe_list(self) -> List[dict]:
        return [{"id": u.id, "name": u.name} for u in self.universes]


def load(db: Session) -> QuantCatalog:
    """켜진 행을 sort_order 순으로. 패널에 열이 없는 팩터 · 모델은 뺀다."""
    columns = set(MBS_IN_QUANT_PANEL.__table__.c.keys())
    rows = (db.query(QuantFactorCatalog).filter(QuantFactorCatalog.use_yn == "Y")
            .order_by(QuantFactorCatalog.sort_order, QuantFactorCatalog.id).all())
    by: Dict[str, List[Item]] = {}
    for r in rows:
        if r.category == "factor" and r.key not in columns:
            continue
        if r.category == "model" and f"p_{r.key}" not in columns:
            continue
        by.setdefault(r.category, []).append(Item(r.key, r.name_ko or r.name, r.desc, r.sub))
    return QuantCatalog(**{f: tuple(by.get(c, ())) for f, c in (
        ("factors", "factor"), ("models", "model"), ("macro", "macro"),
        ("benchmarks", "benchmark"), ("universes", "universe"))})
