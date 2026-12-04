"""MarketPulse 도우미 — 이 서버가 계산하는 값 (백테스트 · 퀀트 · 운영 모니터링).

    clean(v)                    JSON 으로 옮길 수 있게 — 무한대 · NaN 은 None, 실수는 소수 6자리 (dict · list 안까지)
    profile_lookup(db)          종목 코드들 → {코드: 프로필(name · sector · market_cap)} 함수 — 백테스트 · 순위가 받는다
    require_user(user_id)       사용자별 계산(내 전략)에 로그인이 필요할 때
    quant_catalog(db)           퀀트 기준 정보 (quant_factor_catalog 행) — 비운 벤치마크 · 유니버스의 기본값
    run_result · run_compare    백테스트 실행 — 결과 행과 패널 상태(metadata)
    not_found()                 계산 코드의 LookupError → 404
    snapshot · quant_dataset · quant_ranking   퀀트 대시보드 — 적재된 산출물 · 전략 기준 합성 · 기준월 순위

계산 코드는 utils/quant (전략 · 점수 · 패널 · 포트폴리오) 와 utils/backtesting (실행 · 체결 · 성과 · 결과) 에 있다.
numpy · pandas 는 계산할 때 import 한다 (pip install .[backtest]) — 설치 안 된 서버에서도 앱은 뜬다.
"""
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Callable, Iterable, Iterator, Mapping, Optional


from MarketPulsePlatform.core.common.errors import MpError, NotFoundError
from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_IN_STK_PROFILE

#: 편도 거래비용 상한 (bp) — utils/quant 와 같은 값. 벤치마크 목록은 quant_factor_catalog 의 benchmark 행
MAX_COST_BPS = 100


def clean(v: Any) -> Any:
    import numpy as np   # 백테스트 extra (pip install .[backtest]) — 앱은 numpy 없이도 뜬다

    if isinstance(v, (float, np.floating)):
        return None if not np.isfinite(v) else round(float(v), 6)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [clean(x) for x in v]
    return v


def profile_lookup(db: Any) -> Callable[[Iterable[str]], Mapping[str, Any]]:
    """세션 하나로 프로필을 읽는 함수 — 없는 종목은 빠진다."""
    def lookup(symbols: Iterable[str]) -> Mapping[str, Any]:
        codes = [str(c) for c in symbols]
        if not codes:
            return {}
        rows = db.query(MBS_IN_STK_PROFILE).filter(MBS_IN_STK_PROFILE.stk_cd.in_(codes)).all()
        return {
            r.stk_cd: SimpleNamespace(symbol=r.stk_cd, name=r.stk_nm, sector=r.sector,
                                      market_cap=float(r.market_cap) if r.market_cap is not None else None)
            for r in rows
        }

    return lookup


class LoginRequiredError(MpError):
    status_code = 401
    code = "auth_required"


def require_user(user_id: Optional[str]) -> str:
    if not user_id:
        raise LoginRequiredError("로그인이 필요합니다 — 내 전략으로 계산합니다.")
    return str(user_id)


# ── 백테스트 실행 (BacktestResult · BacktestCompare 의 extract) ─────────────
def quant_catalog(db: Any) -> Any:
    """퀀트 기준 정보 (quant_factor_catalog) — 비운 벤치마크 · 유니버스의 기본값."""
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog

    return catalog.load(db)


def run_result(db: Any, user_id: str, strategy: Optional[str], start: Any, end: Any, benchmark: Optional[str],
               cost: Optional[float], months: int) -> dict:
    """{"rows": [실행 결과 + 파생 계열] 또는 [], "metadata": {"panel": 패널 상태}}.
    strategy 가 'pf:<id>' 면 퀀트 포트폴리오(직접 고른 종목 · 비중) — 비용을 비우면 포트폴리오의 비용."""
    from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting import engine, reports
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import portfolio

    profiles = profile_lookup(db)
    benchmark = benchmark or quant_catalog(db).default_benchmark
    with not_found():
        if strategy and strategy.startswith(portfolio.PREFIX):
            result, status = engine.portfolio_backtest(db, user_id, strategy, start, end, benchmark, cost, profiles=profiles)
        else:
            result, status = engine.backtest(db, user_id, strategy, start, end, benchmark,
                                             10.0 if cost is None else cost, profiles=profiles)
    return {"rows": [reports.with_views(result, months)] if result else [], "metadata": {"panel": status}}


def run_compare(db: Any, user_id: str, start: Any, end: Any, benchmark: Optional[str], cost: float) -> dict:
    """같은 조건으로 전략마다(기본 제공 + 내 전략) 실행한 손익 — {"rows", "metadata": {"panel", "skipped"?}}."""
    from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting import engine, reports

    benchmark = benchmark or quant_catalog(db).default_benchmark
    rows, status = engine.compare(db, user_id, start, end, benchmark, cost, profiles=profile_lookup(db))
    return {"rows": [reports.with_cumulative(r) for r in rows], "metadata": {"panel": status}}


@contextmanager
def not_found() -> Iterator[None]:
    """계산 코드의 LookupError(없는 전략 · 남의 것) → 404 not_found."""
    try:
        yield
    except LookupError as exc:
        raise NotFoundError(str(exc)) from exc


# ── 퀀트 대시보드 (QuantDataset · QuantRanking 의 extract) ───────────────────
#: 전략을 고르면 그 전략 점수로 합성을 바꾸는 산출물 (산출물 목록 자체는 mbs_in_quant_snapshot 의 dataset 값)
BY_STRATEGY = ("factors", "factor_returns", "quantiles", "models")


def snapshot(db: Any, universe: str, dataset: str) -> dict:
    """적재된 산출물 한 묶음 — {"rows", "metadata": {universe, loaded, as_of, …meta}}."""
    import json

    from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_IN_QUANT_SNAPSHOT as t

    row = db.query(t).filter(t.universe == universe, t.dataset == dataset).first()
    metadata: dict[str, Any] = {"universe": universe, "loaded": row is not None}
    if row is None:
        return {"rows": [], "metadata": metadata}
    metadata.update(json.loads(row.meta) if row.meta else {})
    metadata["as_of"] = row.base_ymd.isoformat()
    return {"rows": json.loads(row.payload), "metadata": metadata}


def quant_dataset(db: Any, user_id: str, universe: Optional[str], dataset: str, strategy: Optional[str]) -> dict:
    """산출물 + (전략을 고르면) 합성 줄 · 롱숏 곡선 · 분위를 그 전략 점수로. 못 바꾸면 적재값 그대로 (+ note)."""
    universe = universe or quant_catalog(db).default_universe
    data = snapshot(db, universe, dataset)
    if not data["metadata"]["loaded"] or not strategy or dataset not in BY_STRATEGY:
        return data
    rows, meta = by_strategy(db, user_id, universe, strategy, dataset, data["rows"], data["metadata"])
    return {"rows": rows, "metadata": meta}


def by_strategy(db: Any, user_id: str, universe: str, strategy_id: str, dataset: str, rows: list, meta: dict) -> tuple:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import factors, strategies, views
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant.signals import strategy_weights

    if dataset == "models":   # 계산 없이 — 전략이 쓰는 모델에 표시만
        try:
            s = strategies.to_dict(strategies.get_strategy(db, strategy_id, user_id), user_id)
        except LookupError:
            return rows, meta
        used = {s["model"]} if s["score_kind"] == "ml" else {
            f["factor_id"][len(factors.ML_PREFIX):] for f in s["factors"] if factors.is_ml(f["factor_id"])}
        return [{**r, "used": r.get("id") in used} for r in rows], {**meta, "strategy": s["name"]}
    try:
        view = views.strategy_view(db, user_id, universe, strategy_id)
    except LookupError:
        return rows, meta
    except StrategyError as e:
        return rows, {**meta, "note": e.message}
    if not view:
        return rows, meta
    s = view["strategy"]
    weights = strategy_weights(s)
    info = {"strategy_id": s["strategy_id"], "strategy": s["name"], "score_kind": s["score_kind"], "model": s["model"],
            "top_n": s["top_n"], "weights": weights, "composite_name": view["row"]["name"]}
    if dataset == "factors":
        rows = [{**r, "weight": weights.get(r.get("id"))} for r in rows if not r.get("composite")] + [view["row"]]
    elif dataset == "factor_returns":
        rows = [{**r, "composite": view["curve"].get(str(r.get("date"))[:10])} for r in rows]
    else:   # quantiles
        rows = view["quantiles"]
        info["spread"] = view["spread"]
    return rows, {**meta, **info}


def parse_day(v: Optional[str]) -> Any:
    """'YYYY-MM-DD' → date. 비거나 잘못된 값이면 None (화면 변수가 비면 'as_of=' 로 온다)."""
    from datetime import date

    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def quant_ranking(db: Any, user_id: str, universe: Optional[str], strategy: Optional[str], as_of: Optional[Any]) -> dict:
    """기준월 순위 — 그달의 전략 점수 큰 순 (상위 top_n 매수). 없는 전략이면 기본 전략, 계산 못 하면 빈 행 + note."""
    universe = universe or quant_catalog(db).default_universe
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import views
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant.errors import StrategyError

    profiles = profile_lookup(db)
    try:
        rows, meta = views.ranking(db, user_id, universe, strategy, as_of, profiles=profiles)
    except LookupError:
        rows, meta = views.ranking(db, user_id, universe, None, as_of, profiles=profiles)
    except StrategyError as e:
        rows, meta = [], {"loaded": True, "note": e.message}
    return {"rows": rows, "metadata": {**meta, "universe": universe}}
