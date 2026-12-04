"""퀀트 전략 · 포트폴리오 저장소 (웹에서 만들고 고친다).

  GET    /api/strategies                      기본 제공 + 내 전략 (extra.results_metadata: 선택지 · 패널 상태 · 기본 전략)
  POST   /api/strategies                      새 전략
  PUT    /api/strategies/{strategy_id}        내 전략 고치기 (기본 제공은 403 — 복제해서 고친다)
  DELETE /api/strategies/{strategy_id}
  GET    /api/quant-portfolios                내 종목 묶음 (extra.results_metadata: 선택지)
  GET    /api/quant-portfolios/universe       고를 수 있는 종목 — 이름 · 섹터 · 시가총액 · 변동성
  POST · PUT · DELETE /api/quant-portfolios[/{portfolio_id}]

백테스트 실행은 marketpulse provider — /api/backtest/result?strategy=<id 또는 pf:<portfolio_id>> · /api/backtest/compare.
정의 · 검증 · 계산 코드는 providers/models/marketpulse/utils/quant (운영 DB 는 데이터 · 사용자 테이블이 한 파일).
"""
from contextlib import contextmanager
from typing import Iterator, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.auth import ForbiddenError
from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_current_user, get_data_sessions, get_db
from MarketPulsePlatform.core.common import MpResponse, NotFoundError
from MarketPulsePlatform.providers.models.marketpulse.utils import helpers

router = APIRouter(prefix="/api/strategies", tags=["strategies"])
portfolios_router = APIRouter(prefix="/api/quant-portfolios", tags=["strategies"])
PROVIDER = "db"   # 패널은 배치가 적재한 DB 값


@contextmanager
def _data_db() -> Iterator[Optional[Session]]:
    """패널 · 프로필(배치 적재 표)을 읽는 세션 — DATABASE_URL 이 없으면 None (패널 없음으로 본다)."""
    factory = get_data_sessions()
    if factory is None:
        yield None
        return
    with factory() as db:
        yield db


@contextmanager
def _errors() -> Iterator[None]:
    """계산 코드 예외 → 404 · 403 (StrategyError 는 이미 400 bad_param)."""
    try:
        yield
    except LookupError as e:
        raise NotFoundError(str(e)) from e
    except PermissionError as e:
        raise ForbiddenError(str(e)) from e


class FactorWeight(BaseModel):
    factor_id: str = Field(max_length=20)
    weight: float = 1.0


class StrategyBody(BaseModel):
    name: str = Field(..., max_length=100)
    description: Optional[str] = Field(None, max_length=300)
    score_kind: str = "factor"
    model: Optional[str] = None
    factors: list[FactorWeight] = []
    top_n: int = 30
    rebalance: str = "M"
    basket_id: Optional[str] = Field(None, max_length=50)   # 대상 종목 묶음 — 비우면 유니버스 전체
    overlay: Optional[dict] = None                          # 매크로 조건


class Item(BaseModel):
    symbol: str = Field(..., max_length=20)
    weight: Optional[float] = None


class PortfolioBody(BaseModel):
    name: str = Field(..., max_length=100)
    universe: Optional[str] = Field(default=None, max_length=30)   # 비우면 첫 유니버스
    weighting: str = "equal"
    cash_pct: float = 0.0
    rebalance: str = "Q"
    cost_bps: float = 10.0
    items: list[Item] = []


# ── 전략 ─────────────────────────────────────────────────
@router.get("")
def list_strategies(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.backtesting import engine
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog, panel, strategies as svc

    uid = str(user.user_id)
    cat = catalog.load(db)
    with _data_db() as data:
        status = panel.panel_status(panel.load_panel(data, cat.default_universe) if data is not None else None)
    return MpResponse(results=[svc.to_dict(r, uid) for r in svc.list_strategies(db, uid)], provider=PROVIDER,
                      extra={"results_metadata": {**svc.catalog(cat), **engine.catalog(cat), "panel": status,
                                                  "universes": cat.universe_list(),
                                                  "default": svc.default_strategy(db)}})


@router.post("")
def create_strategy(body: StrategyBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import strategies as svc

    uid = str(user.user_id)
    with _errors():
        row = svc.create_strategy(db, uid, body.model_dump())
    return MpResponse(results=[svc.to_dict(row, uid)], provider=PROVIDER)


@router.put("/{strategy_id}")
def update_strategy(strategy_id: str, body: StrategyBody, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import strategies as svc

    uid = str(user.user_id)
    with _errors():
        row = svc.update_strategy(db, uid, strategy_id, body.model_dump())
    return MpResponse(results=[svc.to_dict(row, uid)], provider=PROVIDER)


@router.delete("/{strategy_id}")
def delete_strategy(strategy_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import strategies as svc

    with _errors():
        svc.delete_strategy(db, str(user.user_id), strategy_id)
    return MpResponse(results=[{"deleted": strategy_id}], provider=PROVIDER)


# ── 퀀트 포트폴리오 (종목 묶음) ────────────────────────────
@portfolios_router.get("")
def list_portfolios(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog, portfolio as svc

    return MpResponse(results=[svc.to_dict(r) for r in svc.list_portfolios(db, str(user.user_id))], provider=PROVIDER,
                      extra={"results_metadata": svc.catalog(catalog.load(db))})


@portfolios_router.get("/universe")
def universe(universe: Optional[str] = Query(None, max_length=30, description="비우면 첫 유니버스"),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import catalog, portfolio as svc

    cat = catalog.load(db)
    universe = universe or cat.default_universe
    with _data_db() as data:
        if data is None:
            rows, meta = [], {"loaded": False, "universes": cat.universe_list()}
        else:
            rows, meta = svc.universe_members(data, universe, helpers.profile_lookup(data))
    return MpResponse(results=rows, provider=PROVIDER, extra={"results_metadata": {**meta, "universe": universe}})


@portfolios_router.post("")
def create_portfolio(body: PortfolioBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import portfolio as svc

    return MpResponse(results=[svc.to_dict(svc.create_portfolio(db, str(user.user_id), body.model_dump()))], provider=PROVIDER)


@portfolios_router.put("/{portfolio_id}")
def update_portfolio(portfolio_id: str, body: PortfolioBody, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import portfolio as svc

    with _errors():
        row = svc.update_portfolio(db, str(user.user_id), portfolio_id, body.model_dump())
    return MpResponse(results=[svc.to_dict(row)], provider=PROVIDER)


@portfolios_router.delete("/{portfolio_id}")
def delete_portfolio(portfolio_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    from MarketPulsePlatform.providers.models.marketpulse.utils.quant import portfolio as svc

    with _errors():
        svc.delete_portfolio(db, str(user.user_id), portfolio_id)
    return MpResponse(results=[{"deleted": portfolio_id}], provider=PROVIDER)
