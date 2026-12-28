"""메모 — 사용자별 투자 메모(user_notes). 종목에 붙이거나(ticker_cd) 종목 없이 쓴다. /api/notes. 같은 모양 {results, provider, extra}.

  GET    ""?ticker_cd=&q=        내 메모 — 고정(pinned) 먼저, 그다음 최근 고친 순. ticker_cd 로 종목 거르기, q 로 제목 · 내용 찾기
  POST   ""      {ticker_cd?, title?, content, color?, pinned?}
  PUT    /{note_id}   위 칸 중 보낸 것만 바꾼다 (ticker_cd 를 "" 로 보내면 종목을 뗀다)
  DELETE /{note_id}

종목 코드는 관심종목과 같이 맞춘다 (005930.KS → 005930). 메모는 종목 마스터에 없는 코드도 받는다 — 메모일 뿐이다.
"""
import uuid
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import User, UserNote
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import normalize_code
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/notes", tags=["notes"])

PROVIDER = "notes"
MAX_NOTES = 500
Color = Literal["default", "red", "orange", "yellow", "green", "blue", "purple"]


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class NoteRequest(BaseModel):
    ticker_cd: Optional[str] = Field(default=None, max_length=20)
    title: Optional[str] = Field(default=None, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    color: Color = "default"
    pinned: bool = False


class NoteUpdateRequest(BaseModel):
    ticker_cd: Optional[str] = Field(default=None, max_length=20)
    title: Optional[str] = Field(default=None, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    color: Optional[Color] = None
    pinned: Optional[bool] = None


def _code(raw: Optional[str]) -> Optional[str]:
    code = normalize_code(raw) if raw else ""
    return code or None


def _note(db: Session, user_id: str, note_id: str) -> UserNote:
    n = db.query(UserNote).filter(UserNote.note_id == note_id, UserNote.user_id == user_id).first()
    if n is None:
        raise NotFoundError("Note not found")
    return n


@router.get("")
@router.get("/", include_in_schema=False)
def list_notes(ticker_cd: Optional[str] = Query(None, max_length=20), q: Optional[str] = Query(None, max_length=100),
               db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    query = db.query(UserNote).filter(UserNote.user_id == user.user_id)
    if ticker_cd:
        query = query.filter(UserNote.ticker_cd == _code(ticker_cd))
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(UserNote.title.ilike(like), UserNote.content.ilike(like)))
    notes = query.order_by(UserNote.pinned.desc(), UserNote.updated_at.desc()).all()
    return MpResponse(results=[n.to_dict() for n in notes], provider=PROVIDER)


@router.post("")
@router.post("/", include_in_schema=False)
def create_note(body: NoteRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    if db.query(UserNote).filter(UserNote.user_id == user.user_id).count() >= MAX_NOTES:
        raise LimitError(f"메모는 {MAX_NOTES}개까지 쓸 수 있습니다")
    now = datetime.utcnow()
    n = UserNote(note_id=f"nt_{uuid.uuid4().hex[:16]}", user_id=user.user_id, ticker_cd=_code(body.ticker_cd),
                 title=(body.title or "").strip() or None, content=body.content, color=body.color, pinned=body.pinned,
                 created_at=now, updated_at=now)
    db.add(n)
    db.commit()
    return MpResponse(results=[n.to_dict()], provider=PROVIDER)


@router.put("/{note_id}")
def update_note(note_id: str, body: NoteUpdateRequest, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> MpResponse:
    n = _note(db, user.user_id, note_id)
    sent = body.model_dump(exclude_unset=True)
    if "ticker_cd" in sent:
        n.ticker_cd = _code(sent["ticker_cd"])
    if "title" in sent:
        n.title = (sent["title"] or "").strip() or None
    for k in ("content", "color", "pinned"):
        if sent.get(k) is not None:
            setattr(n, k, sent[k])
    n.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[n.to_dict()], provider=PROVIDER)


@router.delete("/{note_id}")
def delete_note(note_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_note(db, user.user_id, note_id))
    db.commit()
    return MpResponse(results={"deleted": note_id}, provider=PROVIDER)
