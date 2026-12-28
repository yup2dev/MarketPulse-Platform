"""관심종목 — 사용자별 묶음(watchlists)과 종목(watchlist_items). /api/watchlist. 같은 모양 {results, provider, extra}.

  GET    /my-tickers                    내 모든 묶음의 종목 코드 (중복 없이) — 화면의 별표 · 탭 거르기
  POST   /quick-add          {ticker_cd} 기본 묶음(가장 먼저 만든 것, 없으면 만든다)에 추가 — 이미 있으면 그대로
  DELETE /quick-remove/{ticker}         모든 묶음에서 뺀다
  GET    ""                             내 묶음 (+ 종목 수)
  POST   ""                  {name, description}
  PUT    /{watchlist_id}     {name?, description?}
  DELETE /{watchlist_id}
  GET    /{watchlist_id}/items          종목 + 시세(마지막 적재일 종가 · 등락률) · 이름
  POST   /{watchlist_id}/items  {ticker_cd, notes?}   없는 종목 코드는 404, 이미 있으면 409
  DELETE /{watchlist_id}/items/{ticker}
  PUT    /{watchlist_id}/items/reorder  {ticker_orders: [{ticker_cd, sort_order}]}

종목 코드는 대문자 · 국내는 6자리로 맞춘다 (005930.KS → 005930). 시세는 marketpulse provider 의 utils/quotes.
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.auth import ConflictError
from MarketPulsePlatform.app.db.orm import User, Watchlist, WatchlistItem
from MarketPulsePlatform.app.deps import get_current_user, get_data_db, get_db
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import known_code, last_quotes, normalize_code
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

PROVIDER = "watchlist"
DEFAULT_NAME = "관심종목"
MAX_LISTS = 20
MAX_ITEMS = 200


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class ListRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)


class ListUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)


class TickerRequest(BaseModel):
    ticker_cd: str = Field(min_length=1, max_length=20)
    notes: Optional[str] = Field(default=None, max_length=500)


class ReorderRequest(BaseModel):
    ticker_orders: list[dict[str, Any]] = Field(max_length=MAX_ITEMS)


# ── 도우미 ──────────────────────────────────────────────────
def _lists(db: Session, user_id: str) -> list[Watchlist]:
    return db.query(Watchlist).filter(Watchlist.user_id == user_id).order_by(Watchlist.created_at, Watchlist.watchlist_id).all()


def _list(db: Session, user_id: str, watchlist_id: str) -> Watchlist:
    wl = db.query(Watchlist).filter(Watchlist.watchlist_id == watchlist_id, Watchlist.user_id == user_id).first()
    if wl is None:
        raise NotFoundError("Watchlist not found")
    return wl


def _summary(wl: Watchlist) -> dict[str, Any]:
    return {"watchlist_id": wl.watchlist_id, "name": wl.name, "description": wl.description, "count": len(wl.items),
            "tickers": [i.ticker_cd for i in wl.items],
            "created_at": wl.created_at.isoformat() if wl.created_at else None,
            "updated_at": wl.updated_at.isoformat() if wl.updated_at else None}


def _new_list(db: Session, user_id: str, name: str, description: Optional[str] = None) -> Watchlist:
    if db.query(Watchlist).filter(Watchlist.user_id == user_id).count() >= MAX_LISTS:
        raise LimitError(f"관심종목 묶음은 {MAX_LISTS}개까지 만들 수 있습니다")
    now = datetime.utcnow()
    wl = Watchlist(watchlist_id=f"wl_{uuid.uuid4().hex[:16]}", user_id=user_id, name=name.strip(), description=description,
                   created_at=now, updated_at=now)
    db.add(wl)
    db.flush()
    return wl


def _add(db: Session, data: Optional[Session], wl: Watchlist, raw: str, notes: Optional[str] = None) -> tuple[WatchlistItem, bool]:
    """종목 추가 → (항목, 새로 넣었나)."""
    code = normalize_code(raw)
    hit = next((i for i in wl.items if i.ticker_cd == code), None)
    if hit is not None:
        return hit, False
    if not known_code(data, code):
        raise NotFoundError(f"{code}: 종목을 찾을 수 없습니다")
    if len(wl.items) >= MAX_ITEMS:
        raise LimitError(f"한 묶음에 종목은 {MAX_ITEMS}개까지 넣을 수 있습니다")
    item = WatchlistItem(item_id=f"wli_{uuid.uuid4().hex[:16]}", watchlist_id=wl.watchlist_id, ticker_cd=code,
                         sort_order=max((i.sort_order or 0 for i in wl.items), default=-1) + 1, notes=notes,
                         added_at=datetime.utcnow())
    wl.items.append(item)
    wl.updated_at = datetime.utcnow()
    return item, True


def _items(data: Optional[Session], wl: Watchlist) -> list[dict[str, Any]]:
    quotes = last_quotes(data, [i.ticker_cd for i in wl.items])
    return [{**i.to_dict(), **quotes.get(i.ticker_cd, {"symbol": i.ticker_cd})} for i in wl.items]


# ── 빠른 추가 · 빼기 ────────────────────────────────────────
@router.get("/my-tickers")
def my_tickers(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    seen: list[str] = []
    for wl in _lists(db, user.user_id):
        seen += [i.ticker_cd for i in wl.items if i.ticker_cd not in seen]
    return MpResponse(results=seen, provider=PROVIDER)


@router.post("/quick-add")
def quick_add(body: TickerRequest, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
              user: User = Depends(get_current_user)) -> MpResponse:
    lists = _lists(db, user.user_id)
    wl = lists[0] if lists else _new_list(db, user.user_id, DEFAULT_NAME)
    item, _ = _add(db, data, wl, body.ticker_cd, body.notes)
    db.commit()
    return MpResponse(results=[{**item.to_dict(), "watchlist_name": wl.name}], provider=PROVIDER)


@router.delete("/quick-remove/{ticker_cd}")
def quick_remove(ticker_cd: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    code = normalize_code(ticker_cd)
    for wl in _lists(db, user.user_id):
        for item in [i for i in wl.items if i.ticker_cd == code]:
            wl.items.remove(item)
            db.delete(item)
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"removed": code})


# ── 묶음 ────────────────────────────────────────────────────
@router.get("")
def list_watchlists(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=[_summary(wl) for wl in _lists(db, user.user_id)], provider=PROVIDER)


@router.post("")
def create_watchlist(body: ListRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    if any(wl.name == body.name.strip() for wl in _lists(db, user.user_id)):
        raise ConflictError("같은 이름의 관심종목 묶음이 있습니다")
    wl = _new_list(db, user.user_id, body.name, body.description)
    db.commit()
    return MpResponse(results=[_summary(wl)], provider=PROVIDER)


@router.put("/{watchlist_id}")
def update_watchlist(watchlist_id: str, body: ListUpdateRequest, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> MpResponse:
    wl = _list(db, user.user_id, watchlist_id)
    if body.name is not None:
        if any(o.name == body.name.strip() and o.watchlist_id != wl.watchlist_id for o in _lists(db, user.user_id)):
            raise ConflictError("같은 이름의 관심종목 묶음이 있습니다")
        wl.name = body.name.strip()
    if body.description is not None:
        wl.description = body.description
    wl.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[_summary(wl)], provider=PROVIDER)


@router.delete("/{watchlist_id}")
def delete_watchlist(watchlist_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_list(db, user.user_id, watchlist_id))
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": watchlist_id})


# ── 종목 ────────────────────────────────────────────────────
@router.get("/{watchlist_id}/items")
def list_items(watchlist_id: str, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
               user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=_items(data, _list(db, user.user_id, watchlist_id)), provider=PROVIDER)


@router.post("/{watchlist_id}/items")
def add_item(watchlist_id: str, body: TickerRequest, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
             user: User = Depends(get_current_user)) -> MpResponse:
    wl = _list(db, user.user_id, watchlist_id)
    item, created = _add(db, data, wl, body.ticker_cd, body.notes)
    if not created:
        raise ConflictError(f"{item.ticker_cd}: 이미 들어 있는 종목입니다")
    db.commit()
    quote = last_quotes(data, [item.ticker_cd]).get(item.ticker_cd, {})
    return MpResponse(results=[{**item.to_dict(), **quote}], provider=PROVIDER)


@router.delete("/{watchlist_id}/items/{ticker_cd}")
def remove_item(watchlist_id: str, ticker_cd: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    wl = _list(db, user.user_id, watchlist_id)
    code = normalize_code(ticker_cd)
    item = next((i for i in wl.items if i.ticker_cd == code), None)
    if item is None:
        raise NotFoundError(f"{code}: 이 묶음에 없는 종목입니다")
    wl.items.remove(item)
    db.delete(item)
    wl.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"removed": code})


@router.put("/{watchlist_id}/items/reorder")
def reorder_items(watchlist_id: str, body: ReorderRequest, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)) -> MpResponse:
    wl = _list(db, user.user_id, watchlist_id)
    order = {normalize_code(o.get("ticker_cd")): int(o.get("sort_order", 0)) for o in body.ticker_orders if o.get("ticker_cd")}
    for item in wl.items:
        if item.ticker_cd in order:
            item.sort_order = order[item.ticker_cd]
    wl.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[i.ticker_cd for i in sorted(wl.items, key=lambda i: i.sort_order or 0)], provider=PROVIDER)
