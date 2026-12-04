"""팩터 · ML 점수 (Quant) — 전략이 고를 수 있는 점수 재료를 패널에서 꺼내는 법.

서버는 학습하지 않는다. 팩터 z-점수와 표본 밖 ML 확률은 로컬 배치(MarketpulseBatch/jobs/build_quant.py)가
계산해 월별 패널(mbs_in_quant_panel)에 적재한 값이다. 어떤 팩터 · 모델이 있는지는 quant_factor_catalog 행이다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from MarketPulsePlatform.providers.models.marketpulse.utils.quant.catalog import ML_PREFIX, QuantCatalog
from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError

# 팩터 · 모델 목록은 quant_factor_catalog 행 (utils/quant/catalog). ML 점수도 팩터처럼 섞어 쓴다 — 'ml_<모델>'.
# 확률을 달마다 종목 간 z-점수로 바꿔 팩터 z 와 같은 척도로 더한다.
# ML 은 표본 밖 구간(배치 panel 의 ml_start 이후)에만 있어서, 섞은 전략은 그 구간만 계산한다.
ML_NOT_LOADED = "ML 점수가 아직 적재되지 않았어요 — 로컬에서 build_quant.py 를 실행해 주세요"


def is_ml(signal_id: str) -> bool:
    return signal_id.startswith(ML_PREFIX)


def signal(panel: dict, signal_id: str) -> pd.DataFrame:
    """팩터 z (패널 그대로) 또는 ML 확률의 달별 종목 간 z-점수 (처음 쓸 때 계산해 패널에 둔다).
    카탈로그에서 꺼진 재료는 쓸 수 없다."""
    if signal_id not in panel["catalog"].signal_ids:
        raise StrategyError(f"쓸 수 없는 점수 재료예요: {signal_id}")
    if not is_ml(signal_id):
        return panel[signal_id]
    key = f"z_{signal_id}"
    z = panel.get(key)
    if z is None:
        p = panel[f"p_{signal_id[len(ML_PREFIX):]}"]
        if not p.notna().any().any():
            raise StrategyError(ML_NOT_LOADED)
        z = p.sub(p.mean(axis=1), axis=0).div(p.std(axis=1).replace(0, np.nan), axis=0)
        panel[key] = z
    return z


def catalog(cat: QuantCatalog) -> dict:
    """편집 화면의 점수 재료 — 가격 팩터 + ML 점수 (group 으로 나눠 보여 준다)."""
    return {
        "factors": [{"id": f.id, "name": f.name, "desc": f.desc, "group": "factor"} for f in cat.factors]
                   + [{"id": s.id, "name": s.name, "desc": s.desc, "group": "ml", "model": s.id[len(ML_PREFIX):]}
                      for s in cat.ml_signals],
        "models": [{"id": m.id, "name": m.name} for m in cat.models],
    }
