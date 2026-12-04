"""백테스트 랩 저장소 — 사용자별 정의(변수 · 이벤트 · 전략)와 실행 결과 스냅샷. /api/backtest/items · /runs

계산(수식 평가 · 이벤트 탐지 · 백테스트)은 브라우저 엔진이 한다 — 서버는 정의와 결과만 저장한다 (작은 운영 서버의
메모리를 쓰지 않으려고). 그래서 요청 크기와 사용자당 개수에 상한을 둔다. 같은 모양 {results, provider, extra}.

  GET    /items?kind=        내 정의
  POST   /items              새 정의 (변수 · 이벤트 이름은 수식에서 부르는 식별자 — 400, 같은 이름 409, 너무 크면 413)
  PUT    /items/{item_id}    고치기
  DELETE /items/{item_id}
  GET    /runs?strategy_id=  저장한 실행 (자산 곡선 · 거래 없이)
  GET    /runs/latest        가장 최근 실행 하나 (없으면 빈 결과)
  GET    /runs/{run_id}
  POST   /runs               실행 저장 (사용자당 100개)
  DELETE /runs/{run_id}

서버가 계산하는 백테스트(적재된 패널)는 marketpulse provider 의 BacktestResult · BacktestCompare 다 (app/api/backtest.py).
"""
import json
import re
import uuid
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.auth import ConflictError
from MarketPulsePlatform.app.db.orm import User, UserBacktestItem, UserBacktestRun
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

Kind = Literal["variable", "event", "strategy"]
PROVIDER = "backtest"

_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,39}$")   # 수식에서 이름으로 부른다 (strategy 는 표시용이라 자유)
_MAX_SPEC_BYTES = 20_000
_MAX_ITEMS_PER_KIND = 200
_MAX_RUNS = 100
_MAX_RUN_POINTS = 1_000


class TooLargeError(MpError):
    status_code = 413
    code = "too_large"


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class ItemRequest(BaseModel):
    kind: Kind
    name: str = Field(min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    spec: dict[str, Any] = Field(default_factory=dict)


class ItemUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    spec: Optional[dict[str, Any]] = None


class RunRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    strategy_id: Optional[str] = Field(default=None, max_length=50)
    config: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    equity: list[dict[str, Any]] = Field(default_factory=list, max_length=_MAX_RUN_POINTS)
    trades: list[dict[str, Any]] = Field(default_factory=list, max_length=_MAX_RUN_POINTS)


def _check_name(kind: str, name: str) -> str:
    name = name.strip()
    if kind in ("variable", "event") and not _IDENT_RE.match(name):
        raise MpError("이름은 영문 소문자로 시작하고 소문자·숫자·밑줄만 쓸 수 있습니다(최대 40자) — 수식에서 참조됩니다",
                      code="bad_name")
    return name


def _dump(obj: Any, limit: int, label: str) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > limit:
        raise TooLargeError(f"{label} 크기가 너무 큽니다")
    return raw


def _name_taken(db: Session, user_id: str, kind: str, name: str, exclude_id: Optional[str] = None) -> bool:
    q = db.query(UserBacktestItem).filter(UserBacktestItem.user_id == user_id, UserBacktestItem.kind == kind,
                                          UserBacktestItem.name == name)
    if exclude_id:
        q = q.filter(UserBacktestItem.item_id != exclude_id)
    return db.query(q.exists()).scalar()


def _item(db: Session, user_id: str, item_id: str) -> UserBacktestItem:
    item = db.query(UserBacktestItem).filter(UserBacktestItem.item_id == item_id, UserBacktestItem.user_id == user_id).first()
    if not item:
        raise NotFoundError("Item not found")
    return item


def _run(db: Session, user_id: str, run_id: str) -> UserBacktestRun:
    run = db.query(UserBacktestRun).filter(UserBacktestRun.run_id == run_id, UserBacktestRun.user_id == user_id).first()
    if not run:
        raise NotFoundError("Run not found")
    return run


# ── 정의 (변수 · 이벤트 · 전략) ─────────────────────────────
@router.get("/items")
def list_items(kind: Optional[Kind] = Query(None), db: Session = Depends(get_db),
               user: User = Depends(get_current_user)) -> MpResponse:
    q = db.query(UserBacktestItem).filter(UserBacktestItem.user_id == user.user_id)
    if kind:
        q = q.filter(UserBacktestItem.kind == kind)
    return MpResponse(results=[i.to_dict() for i in q.order_by(UserBacktestItem.kind, UserBacktestItem.name)], provider=PROVIDER)


@router.post("/items")
def create_item(body: ItemRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    name = _check_name(body.kind, body.name)
    count = db.query(UserBacktestItem).filter(UserBacktestItem.user_id == user.user_id, UserBacktestItem.kind == body.kind).count()
    if count >= _MAX_ITEMS_PER_KIND:
        raise LimitError(f"{body.kind}는 최대 {_MAX_ITEMS_PER_KIND}개까지 저장할 수 있습니다")
    if _name_taken(db, user.user_id, body.kind, name):
        raise ConflictError(f"같은 이름의 {body.kind}가 이미 있습니다: {name}")
    item = UserBacktestItem(item_id=str(uuid.uuid4()), user_id=user.user_id, kind=body.kind, name=name,
                            description=body.description, spec=_dump(body.spec, _MAX_SPEC_BYTES, "spec"))
    db.add(item)
    db.commit()
    db.refresh(item)
    return MpResponse(results=[item.to_dict()], provider=PROVIDER)


@router.put("/items/{item_id}")
def update_item(item_id: str, body: ItemUpdateRequest, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> MpResponse:
    item = _item(db, user.user_id, item_id)
    if body.name is not None:
        name = _check_name(item.kind, body.name)
        if _name_taken(db, user.user_id, item.kind, name, exclude_id=item.item_id):
            raise ConflictError(f"같은 이름의 {item.kind}가 이미 있습니다: {name}")
        item.name = name
    if body.description is not None:
        item.description = body.description
    if body.spec is not None:
        item.spec = _dump(body.spec, _MAX_SPEC_BYTES, "spec")
    db.commit()
    db.refresh(item)
    return MpResponse(results=[item.to_dict()], provider=PROVIDER)


@router.delete("/items/{item_id}")
def delete_item(item_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_item(db, user.user_id, item_id))
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"results_metadata": {"deleted": item_id}})


# ── 실행 결과 ──────────────────────────────────────────────
@router.get("/runs")
def list_runs(strategy_id: Optional[str] = Query(None), db: Session = Depends(get_db),
              user: User = Depends(get_current_user)) -> MpResponse:
    q = db.query(UserBacktestRun).filter(UserBacktestRun.user_id == user.user_id)
    if strategy_id:
        q = q.filter(UserBacktestRun.strategy_id == strategy_id)
    return MpResponse(results=[r.to_dict(full=False) for r in q.order_by(UserBacktestRun.created_at.desc())], provider=PROVIDER)


@router.get("/runs/latest")
def latest_run(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    """가장 최근에 저장한 실행 하나 (자산 곡선 · 거래 포함) — 결과 위젯이 실행을 고르기 전에 보여 준다.
    /runs/{run_id} 보다 먼저 선언해야 'latest' 가 실행 id 로 잡히지 않는다."""
    run = (db.query(UserBacktestRun).filter(UserBacktestRun.user_id == user.user_id)
           .order_by(UserBacktestRun.created_at.desc()).first())
    return MpResponse(results=[run.to_dict()] if run else [], provider=PROVIDER)


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=[_run(db, user.user_id, run_id).to_dict()], provider=PROVIDER)


@router.post("/runs")
def save_run(body: RunRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    if db.query(UserBacktestRun).filter(UserBacktestRun.user_id == user.user_id).count() >= _MAX_RUNS:
        raise LimitError(f"실행 결과는 최대 {_MAX_RUNS}개까지 저장됩니다 — 오래된 결과를 삭제하세요")
    run = UserBacktestRun(
        run_id=str(uuid.uuid4()), user_id=user.user_id, strategy_id=body.strategy_id, name=body.name,
        config=_dump(body.config, _MAX_SPEC_BYTES, "config"), metrics=_dump(body.metrics, _MAX_SPEC_BYTES, "metrics"),
        equity=_dump(body.equity, 200_000, "equity"), trades=_dump(body.trades, 200_000, "trades"),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return MpResponse(results=[run.to_dict()], provider=PROVIDER)


@router.delete("/runs/{run_id}")
def delete_run(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_run(db, user.user_id, run_id))
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"results_metadata": {"deleted": run_id}})
