"""월별 패널 (Quant 입력 데이터) — 배치가 적재한 mbs_in_quant_panel 을 (월말 × 종목) 행렬로.

    { fwd_ret, close, <팩터>, p_<모델>: DataFrame(월말 × 종목), bench · bench_close: { '^코드': Series }, version,
      catalog: 퀀트 기준 정보(utils/quant/catalog — 어떤 팩터 · 모델 열을 읽을지, 지표 · 벤치마크 이름) }

fwd_ret 는 '그 달 말에 사서 다음 달 말까지' 수익률이다 — 달 d 의 점수로 고른 종목은 d 의 fwd_ret 를 먹는다
(점수는 d 까지의 가격으로 배치가 만든 값이라 미래를 보지 않는다).
행렬로 바로 채우는 이유는 _read_panel 주석 — 작은 운영 서버의 메모리 때문이다.
"""
from __future__ import annotations

import threading
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_IN_QUANT_PANEL
from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog as qc

UNKNOWN_SECTOR = "미분류"


def sector_name(raw: Optional[str]) -> str:
    """종목 프로필의 섹터 그대로 (비어 있으면 미분류)."""
    return raw or UNKNOWN_SECTOR


_PANEL_CACHE: Dict[str, Tuple[tuple, dict]] = {}

# 운영 서버는 메모리가 아주 작다(컨테이너 300MB). 백테스트 화면은 요청 7개를 한꺼번에 보내는데,
# 캐시가 비어 있을 때 스레드마다 패널을 따로 읽으면 그만큼 메모리를 동시에 써서 서버가 스왑에 빠진다
# (2026-11-22 장애). 패널 읽기와 백테스트 계산은 한 번에 하나만 하고, 기다린 요청은 캐시를 쓴다.
_PANEL_LOCK = threading.Lock()


def _panel_version(db: Session, universe: str) -> tuple:
    q = db.query(func.count(MBS_IN_QUANT_PANEL.id), func.max(MBS_IN_QUANT_PANEL.updated_at),
                 func.max(MBS_IN_QUANT_PANEL.base_ymd)).filter(MBS_IN_QUANT_PANEL.universe == universe)
    return tuple(q.one())


def load_panel(db: Session, universe: str) -> Optional[dict]:
    """{ fwd, close, <팩터>, p_<모델>: DataFrame(월말 × 종목), bench: { 코드: Series(fwd) }, version }.
    적재된 행이 없으면 None. 적재가 바뀌기 전까지는 메모리에 둔다."""
    cat = qc.load(db)
    version = (*_panel_version(db, universe), cat.fingerprint())
    if not version[0]:
        return None
    hit = _PANEL_CACHE.get(universe)
    if hit and hit[0] == version:
        return hit[1]
    with _PANEL_LOCK:
        hit = _PANEL_CACHE.get(universe)   # 기다리는 동안 다른 요청이 읽어 두었으면 그걸 쓴다
        if hit and hit[0] == version:
            return hit[1]
        _PANEL_CACHE.pop(universe, None)  # 옛 패널은 새로 읽기 전에 놓아 둘이 함께 메모리에 있지 않게
        panel = _read_panel(db, universe, version, cat)
        _PANEL_CACHE[universe] = (version, panel)
        return panel


def _read_panel(db: Session, universe: str, version: tuple, cat: qc.QuantCatalog) -> dict:
    """패널 행을 (월말 × 종목) 행렬로 바로 채운다.

    행 객체 6만 개 → DataFrame → 피벗 순서로 읽으면 사본이 여러 번 생겨 순간 메모리가 90MB 가량 늘었다
    (운영 서버는 평소 여유가 85MB 안팎 — 백테스트 화면을 열면 스왑에 빠져 멈췄다, 2026-11-23).
    날짜 · 종목 목록을 먼저 읽고, 값은 조금씩 받아 미리 만든 numpy 행렬에 넣는다.
    """
    cols = ["close", "fwd_ret", *cat.factor_ids, *[f"p_{m}" for m in cat.model_ids]]
    conn = db.connection()
    where = "FROM mbs_in_quant_panel WHERE universe = :u"
    stock_dates = [r[0] for r in conn.execute(
        text(f"SELECT DISTINCT base_ymd {where} AND stk_cd NOT LIKE '^%' ORDER BY base_ymd"), {"u": universe})]
    syms = [r[0] for r in conn.execute(
        text(f"SELECT DISTINCT stk_cd {where} AND stk_cd NOT LIKE '^%' ORDER BY stk_cd"), {"u": universe})]
    di = {str(d)[:10]: i for i, d in enumerate(stock_dates)}
    si = {s: j for j, s in enumerate(syms)}
    mats = {c: np.full((len(di), len(si)), np.nan) for c in cols}
    bench_rows: Dict[str, List[tuple]] = {}
    res = conn.execute(text(f"SELECT base_ymd, stk_cd, {', '.join(cols)} {where}"), {"u": universe})
    while True:
        chunk = res.fetchmany(5000)
        if not chunk:
            break
        for row in chunk:
            day, sym = str(row[0])[:10], row[1]
            if sym.startswith("^"):
                bench_rows.setdefault(sym, []).append((day, row[2], row[3]))   # close · fwd_ret
                continue
            i, j = di[day], si[sym]
            for k, c in enumerate(cols):
                v = row[2 + k]
                if v is not None:
                    mats[c][i, j] = v
        del chunk
    index = pd.DatetimeIndex(pd.to_datetime(list(di)), name="base_ymd")
    columns = pd.Index(syms, name="stk_cd")
    panel = {c: pd.DataFrame(m, index=index, columns=columns) for c, m in mats.items()}

    def series(rows: List[tuple], k: int) -> pd.Series:
        rows = sorted(rows)
        return pd.Series([np.nan if r[k] is None else float(r[k]) for r in rows],
                         index=pd.DatetimeIndex(pd.to_datetime([r[0] for r in rows]), name="base_ymd"), dtype=float)

    panel["bench"] = {code: series(rows, 2) for code, rows in bench_rows.items()}
    panel["bench_close"] = {code: series(rows, 1) for code, rows in bench_rows.items()}
    panel["version"] = version
    panel["catalog"] = cat
    return panel


def panel_status(panel: Optional[dict]) -> dict:
    if not panel:
        return {"loaded": False}
    fwd = panel["fwd_ret"]
    have = fwd.index[fwd.notna().any(axis=1)]
    cat = panel["catalog"]
    ml_have = fwd.index[:0]
    for m in cat.model_ids:      # 처음 있는 모델의 표본 밖 시작 (모델들은 같은 구간을 학습한다)
        p = panel[f"p_{m}"]
        ml_have = p.index[p.notna().any(axis=1)]
        if len(ml_have):
            break
    return {
        "loaded": True,
        "start": have[0].date().isoformat() if len(have) else None,
        "end": have[-1].date().isoformat() if len(have) else None,
        # 마지막 달 — 다음 달 수익률은 아직 없지만 점수는 있는 '이번 달' (순위 기준월 선택의 끝)
        "last": panel["close"].index[-1].date().isoformat() if len(panel["close"].index) else None,
        "months": int(len(have)),
        "members": int(fwd.shape[1]),
        "ml_start": ml_have[0].date().isoformat() if len(ml_have) else None,
        "benchmarks": sorted(b for b in panel["bench"] if b in cat.benchmark_names),
        "macro": sorted(m for m in cat.macro_ids if m in panel["bench_close"]),
        "as_of": panel["version"][2].isoformat() if panel["version"][2] else None,
    }
