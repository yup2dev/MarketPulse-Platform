"""MarketPulse 도우미 — 이 서버가 계산하는 값 (백테스트 · 퀀트 · 운영 모니터링).

    clean(v)                    JSON 으로 옮길 수 있게 — 무한대 · NaN 은 None, 실수는 소수 6자리 (dict · list 안까지)
    profile_lookup(db)          종목 코드들 → {코드: 프로필(name · sector · market_cap)} 함수 — 백테스트 · 순위가 받는다
    require_user(user_id)       사용자별 계산(내 전략)에 로그인이 필요할 때
    quant_catalog(db)           퀀트 기준 정보 (quant_factor_catalog 행) — 비운 벤치마크 · 유니버스의 기본값
    run_result · run_compare    백테스트 실행 — 결과 행과 패널 상태(metadata)
    not_found()                 계산 코드의 LookupError → 404
    snapshot · quant_dataset · quant_ranking   퀀트 대시보드 — 적재된 산출물 · 전략 기준 합성 · 기준월 순위
    batch_summary · batch_jobs · batch_runs    배치 모니터링 — 로컬 배치가 올린 작업 목록 · 실행 기록 · 테이블 최신 기준일

계산 코드는 utils/quant (전략 · 점수 · 패널 · 포트폴리오) 와 utils/backtesting (실행 · 체결 · 성과 · 결과) 에 있다.
numpy · pandas 는 계산할 때 import 한다 (pip install .[backtest]) — 설치 안 된 서버에서도 앱은 뜬다.
"""
import json
import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any, Callable, Iterable, Iterator, Mapping, Optional

from sqlalchemy import inspect, text

from MarketPulsePlatform.core.common.errors import MpError, NotFoundError
from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_BATCH_JOB, MBS_BATCH_RUN, MBS_BATCH_TABLE, MBS_IN_STK_PROFILE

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


# ── 배치 모니터링 (BatchSummary · BatchJobs · BatchRuns 의 extract) ──────────────
#: 실행 상태 → 표의 꼬리표 (글자, 색). ok · error 는 시장 색(상승 빨강 · 하락 파랑)이 아닌 정상 초록 · 오류 빨강
BATCH_STATUS = {
    "success": ("성공", "ok"),
    "failed": ("실패", "error"),
    "running": ("실행 중", "accent"),
    "skipped": ("건너뜀", None),
}
KST = timedelta(hours=9)
_TABLE_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,63}$")


def kst(at: Any, fmt: str = "%m-%d %H:%M") -> Optional[str]:
    """UTC 시각(배치는 UTC 로 적는다) → KST 글자."""
    if not at:
        return None
    if isinstance(at, str):
        try:
            at = datetime.fromisoformat(at)
        except ValueError:
            return at
    return (at + KST).strftime(fmt)


def ago(at: Any, now: Optional[datetime] = None) -> Optional[str]:
    """얼마 전인지 — '3분 전' · '5시간 전' · '2일 전'."""
    if not at:
        return None
    if isinstance(at, str):
        at = datetime.fromisoformat(at)
    sec = max(0, int(((now or datetime.utcnow()) - at).total_seconds()))
    if sec < 3600:
        return f"{max(1, sec // 60)}분 전"
    if sec < 86400:
        return f"{sec // 3600}시간 전"
    return f"{sec // 86400}일 전"


def run_row(run: Any) -> dict:
    """실행 기록 한 행 → 화면 행 (_state · _tone 꼬리표)."""
    label, tone = BATCH_STATUS.get(run.status, (run.status, None))
    try:
        detail = json.loads(run.detail) if run.detail else {}
    except ValueError:
        detail = {}
    return {
        "run_id": run.run_id, "job": run.job, "status": run.status,
        "started": kst(run.started_at), "ago": ago(run.started_at),
        "duration_s": round(run.duration_s, 1) if run.duration_s is not None else None,
        "rows": run.rows, "tables": " · ".join(f"{k} {v:,}" for k, v in detail.items() if isinstance(v, int)),
        "message": run.message, "host": run.host, "synced": kst(run.synced_at),
        "_state": label, "_tone": tone,
    }


def table_state(db: Any, table: str, known: set, counted: Optional[dict] = None) -> dict:
    """적재 테이블 하나의 최신 기준일 · 행 수.

    반영(sync)이 센 값(mbs_batch_table)이 있으면 그것을 쓴다. 없을 때만 직접 센다 — 큰 테이블은 몇 초 걸린다.
    테이블 이름은 DB 에 있는 이름만 SQL 에 넣는다.
    """
    if table not in known or not _TABLE_NAME.match(table):
        return {"table": table, "latest": None, "count": None}
    if counted and table in counted:
        return counted[table]
    cols = {c["name"] for c in inspect(db.get_bind()).get_columns(table)}
    latest = db.execute(text(f"SELECT MAX(base_ymd) FROM {table}")).scalar() if "base_ymd" in cols else None
    count = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
    return {"table": table, "latest": str(latest)[:10] if latest else None, "count": count}


def counted_tables(db: Any, known: set) -> dict:
    """반영(sync)이 센 테이블 상태 {테이블: {table, latest, count}} — mbs_batch_table 이 아직 없으면 빈 dict."""
    if "mbs_batch_table" not in known:
        return {}
    return {t.table_name: {"table": t.table_name, "latest": t.latest_ymd, "count": t.row_count}
            for t in db.query(MBS_BATCH_TABLE).all() if t.row_count is not None}


def last_runs(db: Any, job: str) -> tuple[Any, Any]:
    """작업의 마지막 실행 · 마지막 성공 시각."""
    last = (db.query(MBS_BATCH_RUN).filter(MBS_BATCH_RUN.job == job)
            .order_by(MBS_BATCH_RUN.started_at.desc()).first())
    ok = (db.query(MBS_BATCH_RUN.started_at).filter(MBS_BATCH_RUN.job == job, MBS_BATCH_RUN.status == "success")
          .order_by(MBS_BATCH_RUN.started_at.desc()).first())
    return last, ok


def batch_jobs(db: Any) -> list[dict]:
    """작업마다 — 마지막 실행 · 상태 · 적재 테이블의 최신 기준일 (작업 목록은 mbs_batch_job, 배치가 올린다)."""
    known = set(inspect(db.get_bind()).get_table_names())
    counted = counted_tables(db, known)
    out = []
    for job in db.query(MBS_BATCH_JOB).order_by(MBS_BATCH_JOB.sort_seq, MBS_BATCH_JOB.job).all():
        last, ok = last_runs(db, job.job)
        tables = [table_state(db, t.strip(), known, counted) for t in (job.tables or "").split(",") if t.strip()]
        dates = [t["latest"] for t in tables if t["latest"]]
        row = run_row(last) if last else {"_state": "기록 없음", "_tone": None}
        out.append({
            **row, "job": job.job, "name": job.name, "description": job.description, "schedule": job.schedule,
            "last_success": kst(ok[0]) if ok else None,
            "data_as_of": max(dates) if dates else None,
            "tables": " · ".join(
                f"{t['table']} {t['latest'] or ''} ({t['count']:,})".replace("  ", " ") if t["count"] is not None else f"{t['table']} (없음)"
                for t in tables),
        })
    return out


def batch_runs(db: Any, job: Optional[str], status: Optional[str], limit: int) -> list[dict]:
    """최근 실행 기록 (새것부터) — 작업 · 상태로 거른다."""
    q = db.query(MBS_BATCH_RUN)
    if job:
        q = q.filter(MBS_BATCH_RUN.job == job)
    if status:
        q = q.filter(MBS_BATCH_RUN.status == status)
    return [run_row(r) for r in q.order_by(MBS_BATCH_RUN.started_at.desc()).limit(limit).all()]


def batch_summary(db: Any) -> list[dict]:
    """한 줄 요약 — 마지막 실행 · 마지막 운영 반영 · 24시간 실패 · 작업 상태."""
    now = datetime.utcnow()
    last = db.query(MBS_BATCH_RUN).filter(MBS_BATCH_RUN.job != "sync").order_by(MBS_BATCH_RUN.started_at.desc()).first()
    sync = (db.query(MBS_BATCH_RUN).filter(MBS_BATCH_RUN.job == "sync", MBS_BATCH_RUN.status == "success")
            .order_by(MBS_BATCH_RUN.started_at.desc()).first())
    failed = db.query(MBS_BATCH_RUN).filter(MBS_BATCH_RUN.status == "failed",
                                            MBS_BATCH_RUN.started_at >= now - timedelta(days=1)).count()
    jobs = [last_runs(db, j)[0] for (j,) in db.query(MBS_BATCH_JOB.job).all()]     # 테이블은 세지 않는다
    bad = sum(1 for last in jobs if last is not None and last.status == "failed")
    return [
        {"id": "last", "label": "마지막 실행", "lead": True,
         "value": ago(last.started_at, now) if last else "없음", "sub": f"{last.job} · {kst(last.started_at)}" if last else None},
        {"id": "sync", "label": "운영 반영", "value": ago(sync.started_at, now) if sync else "없음",
         "sub": kst(sync.started_at) if sync else None},
        {"id": "failed", "label": "24시간 실패", "value": str(failed), "tone": "error" if failed else None},
        {"id": "jobs", "label": "작업", "value": f"{len(jobs) - bad} / {len(jobs)} 정상",
         "sub": f"실패 {bad}" if bad else None, "tone": "error" if bad else None},
    ]
