"""내 포트폴리오 — 포트폴리오 · 거래 내역을 저장한다. /api/user-portfolio

보유 · 손익 · 비중 · 성과 · 거래 목록 읽기는 marketpulse provider 의 Portfolio* 모델이다 (/api/data/marketpulse/PortfolioHoldings …).

  GET    /portfolios                         내 포트폴리오 (+ 요약)
  POST   /portfolios                         {name, description?, currency(KRW · USD), benchmark?}
  GET    /portfolios/{id}                    하나 (+ 요약)
  PUT    /portfolios/{id}  ·  DELETE /portfolios/{id}
  POST   /portfolios/{id}/transactions       {ticker_cd, transaction_type(BUY · SELL · DIVIDEND), quantity, price, transaction_date, …}
  PUT    /portfolios/{id}/transactions/{tid} · DELETE …
  POST   /portfolios/{id}/refresh-prices     보유 표(holdings)를 지금 값으로 다시 적는다
  GET    /price-at-date?ticker=&date=        그날 종가 (거래 입력 도움)

거래를 바꾸면 보유 표(holdings)를 다시 적는다 — 보유는 언제나 거래에서 계산한 값이다 (marketpulse provider 의 utils/portfolio).
가진 수량보다 많이 파는 거래는 400 (oversell).
"""
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.auth import ConflictError
from MarketPulsePlatform.app.db.orm import Holding, Portfolio, Transaction, User
from MarketPulsePlatform.app.deps import get_current_user, get_data_db, get_db
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError
from MarketPulsePlatform.providers.models.marketpulse.utils import portfolio as calc
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import fx_history, known_code, last_quotes, normalize_code, price_on

router = APIRouter(prefix="/api/user-portfolio", tags=["portfolio"])

PROVIDER = "portfolio"
MAX_PORTFOLIOS = 20
MAX_TRANSACTIONS = 2000


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class OversellError(MpError):
    status_code = 400
    code = "oversell"


class PortfolioRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    currency: Literal["KRW", "USD"] = "KRW"
    benchmark: Optional[str] = Field(default=None, max_length=20)
    is_default: bool = False


class PortfolioUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    currency: Optional[Literal["KRW", "USD"]] = None
    benchmark: Optional[str] = Field(default=None, max_length=20)
    is_default: Optional[bool] = None


class TransactionRequest(BaseModel):
    ticker_cd: str = Field(min_length=1, max_length=20)
    transaction_type: Literal["BUY", "SELL", "DIVIDEND"]
    quantity: float = Field(gt=0)
    price: float = Field(ge=0)
    commission: float = Field(default=0, ge=0)
    tax: float = Field(default=0, ge=0)
    transaction_date: date
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("transaction_type", mode="before")
    @classmethod
    def _upper(cls, v: Any) -> Any:
        return str(v).upper() if v is not None else v

    @field_validator("transaction_date")
    @classmethod
    def _not_future(cls, v: date) -> date:
        if v > date.today() + timedelta(days=1):
            raise ValueError("미래 날짜의 거래는 넣을 수 없습니다")
        return v


# ── 도우미 ──────────────────────────────────────────────────
def _portfolio(db: Session, user_id: str, portfolio_id: str) -> Portfolio:
    p = db.query(Portfolio).filter(Portfolio.portfolio_id == portfolio_id, Portfolio.user_id == user_id).first()
    if p is None:
        raise NotFoundError("Portfolio not found")
    return p


def _tx_dicts(p: Portfolio) -> list[dict[str, Any]]:
    return calc.tx_dicts(p.transactions)


def _book(p: Portfolio, extra: Optional[list[dict[str, Any]]] = None, drop: Optional[str] = None):
    txs = [t for t in _tx_dicts(p) if t["transaction_id"] != drop] + (extra or [])
    try:
        return calc.holdings_from(txs)
    except ValueError as e:
        raise OversellError(str(e)) from e


def _valued(data: Optional[Session], p: Portfolio):
    book, realized = _book(p)
    quotes = last_quotes(data, set(book) | set(realized))
    return calc.valued(book, realized, quotes, fx_history(data), p.currency or "KRW")


def _write_holdings(db: Session, data: Optional[Session], p: Portfolio) -> None:
    """보유 표를 거래에서 다시 적는다 (다른 화면 · 옛 경로가 읽는 표)."""
    rows, _ = _valued(data, p)
    db.query(Holding).filter(Holding.portfolio_id == p.portfolio_id).delete()
    now = datetime.utcnow()
    for r in rows:
        db.add(Holding(holding_id=f"h_{uuid.uuid4().hex[:16]}", portfolio_id=p.portfolio_id, ticker_cd=r["ticker_cd"],
                       quantity=r["quantity"], avg_cost=r["avg_cost"], current_price=r["current_price"], total_cost=r["total_cost"],
                       market_value=r["market_value"], unrealized_pnl=r["unrealized_pnl"], unrealized_pnl_pct=r["unrealized_pnl_pct"],
                       updated_at=now))


def _with_summary(data: Optional[Session], p: Portfolio) -> dict[str, Any]:
    _, summary = _valued(data, p)
    return {**p.to_dict(), "summary": summary, "transactions": len(p.transactions)}


# ── 포트폴리오 ──────────────────────────────────────────────
@router.get("/portfolios")
def list_portfolios(db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                    user: User = Depends(get_current_user)) -> MpResponse:
    ps = db.query(Portfolio).filter(Portfolio.user_id == user.user_id).order_by(Portfolio.is_default.desc(), Portfolio.created_at).all()
    return MpResponse(results=[_with_summary(data, p) for p in ps], provider=PROVIDER)


@router.post("/portfolios")
def create_portfolio(body: PortfolioRequest, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                     user: User = Depends(get_current_user)) -> MpResponse:
    mine = db.query(Portfolio).filter(Portfolio.user_id == user.user_id).all()
    if len(mine) >= MAX_PORTFOLIOS:
        raise LimitError(f"포트폴리오는 {MAX_PORTFOLIOS}개까지 만들 수 있습니다")
    if any(p.name == body.name.strip() for p in mine):
        raise ConflictError("같은 이름의 포트폴리오가 있습니다")
    if body.is_default or not mine:
        for p in mine:
            p.is_default = False
    now = datetime.utcnow()
    p = Portfolio(portfolio_id=f"pf_{uuid.uuid4().hex[:16]}", user_id=user.user_id, name=body.name.strip(), description=body.description,
                  currency=body.currency, benchmark=body.benchmark, is_default=body.is_default or not mine, created_at=now, updated_at=now)
    db.add(p)
    db.commit()
    return MpResponse(results=[_with_summary(data, p)], provider=PROVIDER)


@router.get("/portfolios/{portfolio_id}")
def get_portfolio(portfolio_id: str, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                  user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=[_with_summary(data, _portfolio(db, user.user_id, portfolio_id))], provider=PROVIDER)


@router.put("/portfolios/{portfolio_id}")
def update_portfolio(portfolio_id: str, body: PortfolioUpdateRequest, db: Session = Depends(get_db),
                     data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    p = _portfolio(db, user.user_id, portfolio_id)
    if body.name is not None:
        if db.query(Portfolio).filter(Portfolio.user_id == user.user_id, Portfolio.name == body.name.strip(),
                                      Portfolio.portfolio_id != p.portfolio_id).first():
            raise ConflictError("같은 이름의 포트폴리오가 있습니다")
        p.name = body.name.strip()
    for field in ("description", "currency", "benchmark"):
        if getattr(body, field) is not None:
            setattr(p, field, getattr(body, field))
    if body.is_default:
        db.query(Portfolio).filter(Portfolio.user_id == user.user_id).update({"is_default": False})
        p.is_default = True
    p.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[_with_summary(data, p)], provider=PROVIDER)


@router.delete("/portfolios/{portfolio_id}")
def delete_portfolio(portfolio_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_portfolio(db, user.user_id, portfolio_id))
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": portfolio_id})


@router.post("/portfolios/{portfolio_id}/refresh-prices")
def refresh_prices(portfolio_id: str, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                   user: User = Depends(get_current_user)) -> MpResponse:
    p = _portfolio(db, user.user_id, portfolio_id)
    _write_holdings(db, data, p)
    db.commit()
    rows, s = _valued(data, p)
    return MpResponse(results=rows, provider=PROVIDER, extra={"summary": s})


# ── 거래 ────────────────────────────────────────────────────
def _fill(t: Transaction, body: TransactionRequest, code: str) -> None:
    t.ticker_cd = code
    t.transaction_type = body.transaction_type
    t.quantity = body.quantity
    t.price = body.price
    t.commission = body.commission
    t.tax = body.tax
    t.total_amount = body.quantity * body.price + (body.commission + body.tax) * (1 if body.transaction_type == "BUY" else -1)
    t.transaction_date = datetime.combine(body.transaction_date, datetime.min.time())
    t.notes = body.notes
    t.updated_at = datetime.utcnow()


def _as_dict(body: TransactionRequest, code: str, tid: str) -> dict[str, Any]:
    return {**body.model_dump(), "ticker_cd": code, "transaction_id": tid, "created_at": datetime.utcnow()}


@router.post("/portfolios/{portfolio_id}/transactions")
def add_transaction(portfolio_id: str, body: TransactionRequest, db: Session = Depends(get_db),
                    data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    p = _portfolio(db, user.user_id, portfolio_id)
    if len(p.transactions) >= MAX_TRANSACTIONS:
        raise LimitError(f"한 포트폴리오의 거래는 {MAX_TRANSACTIONS}건까지 넣을 수 있습니다")
    code = normalize_code(body.ticker_cd)
    if not known_code(data, code):
        raise NotFoundError(f"{code}: 종목을 찾을 수 없습니다")
    tid = f"tx_{uuid.uuid4().hex[:16]}"
    _book(p, extra=[_as_dict(body, code, tid)])           # 팔 수량 검사
    t = Transaction(transaction_id=tid, portfolio_id=p.portfolio_id, created_at=datetime.utcnow())
    _fill(t, body, code)
    p.transactions.append(t)
    p.updated_at = datetime.utcnow()
    _write_holdings(db, data, p)
    db.commit()
    return MpResponse(results=[t.to_dict()], provider=PROVIDER)


@router.put("/portfolios/{portfolio_id}/transactions/{transaction_id}")
def update_transaction(portfolio_id: str, transaction_id: str, body: TransactionRequest, db: Session = Depends(get_db),
                       data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    p = _portfolio(db, user.user_id, portfolio_id)
    t = next((t for t in p.transactions if t.transaction_id == transaction_id), None)
    if t is None:
        raise NotFoundError("Transaction not found")
    code = normalize_code(body.ticker_cd)
    if code != t.ticker_cd and not known_code(data, code):
        raise NotFoundError(f"{code}: 종목을 찾을 수 없습니다")
    _book(p, extra=[_as_dict(body, code, transaction_id)], drop=transaction_id)
    _fill(t, body, code)
    _write_holdings(db, data, p)
    db.commit()
    return MpResponse(results=[t.to_dict()], provider=PROVIDER)


@router.delete("/portfolios/{portfolio_id}/transactions/{transaction_id}")
def delete_transaction(portfolio_id: str, transaction_id: str, db: Session = Depends(get_db),
                       data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    p = _portfolio(db, user.user_id, portfolio_id)
    t = next((t for t in p.transactions if t.transaction_id == transaction_id), None)
    if t is None:
        raise NotFoundError("Transaction not found")
    _book(p, drop=transaction_id)                          # 지우면 나중 매도가 보유를 넘지 않나
    p.transactions.remove(t)
    db.delete(t)
    _write_holdings(db, data, p)
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": transaction_id})


@router.get("/price-at-date")
def price_at_date(ticker: str, date_: date = Query(alias="date"), data: Optional[Session] = Depends(get_data_db),
                  user: User = Depends(get_current_user)) -> MpResponse:
    code = normalize_code(ticker)
    hit = price_on(data, code, date_)
    if hit is None:
        raise NotFoundError(f"{code}: {date_} 이전 종가가 없습니다")
    return MpResponse(results={"ticker_cd": code, **hit}, provider=PROVIDER)
