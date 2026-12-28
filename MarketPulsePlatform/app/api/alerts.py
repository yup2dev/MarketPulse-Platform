"""가격 알림 — /api/alerts. 조건이 맞으면 이력을 남기고 꺼진다 (다시 켜면 또 본다). 검사는 app/services/alerts.

  GET    /?is_active=           내 알림 (+ 시세 · 조건 설명) — 열 때 내 알림을 한 번 검사한다
  POST   /                      {ticker_cd, condition_type, threshold_value, message?}
  PUT    /{alert_id}            {condition_type?, threshold_value?, message?, is_active?}
  POST   /{alert_id}/toggle     켜기 · 끄기
  DELETE /{alert_id}
  POST   /{alert_id}/test       지금 시세로 조건이 맞는지 (울리지 않는다)
  GET    /history?alert_id=&limit=   울린 이력 (최근 순)
  GET    /unread                안 본 이력 수 — 머리줄 종 배지
  POST   /history/read          이력을 모두 본 것으로
"""
import uuid
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import Alert, AlertHistory, User
from MarketPulsePlatform.app.deps import get_app_sessions, get_current_user, get_data_db, get_db
from MarketPulsePlatform.app.services import alerts as checker
from MarketPulsePlatform.app.services import batch_health, telegram
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import known_code, last_quotes, normalize_code
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

PROVIDER = "alerts"
MAX_ALERTS = 100
Condition = Literal["price_above", "price_below", "change_up", "change_down"]


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class AlertRequest(BaseModel):
    ticker_cd: str = Field(min_length=1, max_length=20)
    condition_type: Condition
    threshold_value: float = Field(gt=0)
    message: Optional[str] = Field(default=None, max_length=300)


class AlertUpdateRequest(BaseModel):
    condition_type: Optional[Condition] = None
    threshold_value: Optional[float] = Field(default=None, gt=0)
    message: Optional[str] = Field(default=None, max_length=300)
    is_active: Optional[bool] = None


def _alert(db: Session, user_id: str, alert_id: str) -> Alert:
    a = _own(db, user_id).filter(Alert.alert_id == alert_id).first()
    if a is None:
        raise NotFoundError("Alert not found")
    return a


def _rows(data: Optional[Session], alerts: list[Alert]) -> list[dict]:
    quotes = last_quotes(data, {a.ticker_cd for a in alerts if a.ticker_cd})
    out = []
    for a in alerts:
        q = quotes.get(a.ticker_cd, {})
        out.append({**a.to_dict(), "name": q.get("name"), "price": q.get("price"), "change_pct": q.get("change_pct"),
                    "currency": q.get("currency"), "price_date": q.get("date"), "condition_text": checker.describe(a),
                    "met_now": checker.met(a.condition_type or "", float(a.threshold_value or 0), q) is not None})
    return out


def _mine(db: Session, user_id: str):
    """시스템 알림(배치 상태 — services.batch_health)까지 — 안 읽은 수 · 읽음 표시용."""
    return db.query(Alert).filter(Alert.user_id == user_id)


def _own(db: Session, user_id: str):
    """사용자가 만든 가격 알림만 — 목록 · 개수 제한 · 고치기 · 지우기."""
    return _mine(db, user_id).filter(Alert.alert_type != batch_health.SYSTEM)


@router.get("/unread")
def unread(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    n = (db.query(AlertHistory).join(Alert, Alert.alert_id == AlertHistory.alert_id)
         .filter(Alert.user_id == user.user_id, AlertHistory.is_sent.isnot(True)).count())
    return MpResponse(results={"unread": n}, provider=PROVIDER)


@router.get("/history")
def history(alert_id: Optional[str] = None, limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db),
            user: User = Depends(get_current_user)) -> MpResponse:
    q = (db.query(AlertHistory, Alert).join(Alert, Alert.alert_id == AlertHistory.alert_id).filter(Alert.user_id == user.user_id))
    if alert_id:
        q = q.filter(AlertHistory.alert_id == alert_id)
    rows = q.order_by(AlertHistory.triggered_at.desc()).limit(limit).all()
    return MpResponse(results=[{**h.to_dict(), "ticker_cd": a.ticker_cd, "condition_type": a.condition_type} for h, a in rows],
                      provider=PROVIDER)


@router.post("/history/read")
def mark_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    ids = [a.alert_id for a in _mine(db, user.user_id)]
    n = 0
    if ids:
        n = (db.query(AlertHistory).filter(AlertHistory.alert_id.in_(ids), AlertHistory.is_sent.isnot(True))
             .update({"is_sent": True}, synchronize_session=False))
        db.commit()
    return MpResponse(results={"read": n}, provider=PROVIDER)


@router.get("")
@router.get("/", include_in_schema=False)
def list_alerts(background: BackgroundTasks, is_active: Optional[bool] = None, db: Session = Depends(get_db),
                data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    fired = checker.check(db, data, user.user_id)
    if fired:   # 화면 밖(텔레그램)으로도 — 응답을 기다리게 하지 않는다
        background.add_task(telegram.deliver, get_app_sessions(), checker.outbound(fired))
    q = _own(db, user.user_id)
    if is_active is not None:
        q = q.filter(Alert.is_active.is_(is_active))
    alerts = q.order_by(Alert.is_active.desc(), Alert.created_at.desc()).all()
    return MpResponse(results=_rows(data, alerts), provider=PROVIDER, extra={"fired": fired})


@router.post("")
@router.post("/", include_in_schema=False)
def create_alert(body: AlertRequest, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                 user: User = Depends(get_current_user)) -> MpResponse:
    if _own(db, user.user_id).count() >= MAX_ALERTS:
        raise LimitError(f"알림은 {MAX_ALERTS}개까지 만들 수 있습니다")
    code = normalize_code(body.ticker_cd)
    if not known_code(data, code):
        raise NotFoundError(f"{code}: 종목을 찾을 수 없습니다")
    now = datetime.utcnow()
    a = Alert(alert_id=f"al_{uuid.uuid4().hex[:16]}", user_id=user.user_id, alert_type="price", ticker_cd=code,
              condition_type=body.condition_type, threshold_value=body.threshold_value, is_active=True,
              notification_method="in_app", message=body.message, trigger_count=0, created_at=now, updated_at=now)
    db.add(a)
    db.commit()
    return MpResponse(results=_rows(data, [a]), provider=PROVIDER)


@router.put("/{alert_id}")
def update_alert(alert_id: str, body: AlertUpdateRequest, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                 user: User = Depends(get_current_user)) -> MpResponse:
    a = _alert(db, user.user_id, alert_id)
    for field in ("condition_type", "threshold_value", "message", "is_active"):
        if getattr(body, field) is not None:
            setattr(a, field, getattr(body, field))
    a.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=_rows(data, [a]), provider=PROVIDER)


@router.post("/{alert_id}/toggle")
def toggle_alert(alert_id: str, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
                 user: User = Depends(get_current_user)) -> MpResponse:
    a = _alert(db, user.user_id, alert_id)
    a.is_active = not a.is_active
    a.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=_rows(data, [a]), provider=PROVIDER)


@router.delete("/{alert_id}")
def delete_alert(alert_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    a = _alert(db, user.user_id, alert_id)
    db.query(AlertHistory).filter(AlertHistory.alert_id == a.alert_id).delete()
    db.delete(a)
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": alert_id})


@router.post("/{alert_id}/test")
def test_alert(alert_id: str, db: Session = Depends(get_db), data: Optional[Session] = Depends(get_data_db),
               user: User = Depends(get_current_user)) -> MpResponse:
    row = _rows(data, [_alert(db, user.user_id, alert_id)])[0]
    return MpResponse(results={"met": row["met_now"], "price": row["price"], "change_pct": row["change_pct"],
                               "price_date": row["price_date"], "condition_text": row["condition_text"]}, provider=PROVIDER)
