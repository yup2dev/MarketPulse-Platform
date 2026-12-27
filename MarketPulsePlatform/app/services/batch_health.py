"""배치 상태 알림 — 로컬 배치가 실패했거나 운영 반영(sync)이 오래 멈추면 관리자의 알림 벨에 남긴다.

배치는 사용자 PC 에서 돈다 (로그온해 있을 때만). 실패해도 운영 화면(/admin?tab=batch)을 열어야만 보였다.
여기서는 가격 알림과 같은 주기(alerts.alert_loop)로 mbs_batch_run 을 보고, 관리자마다 시스템 알림 한 줄
(Alert alert_type='system', 사용자 알림 목록에는 안 보인다)에 이력(AlertHistory)을 붙인다 — 안 읽은 이력 = 종 배지.

    실패     status='failed' 실행 하나마다 한 번 (최근 FAILED_LOOKBACK 안에 시작한 것만 — 처음 켤 때 옛 실패로 넘치지 않게)
    멈춤     마지막으로 성공한 sync 가 stale_hours 보다 오래됐으면 하루(UTC 날짜)에 한 번

같은 일을 두 번 알리지 않도록 이력 id 를 (관리자, 실행 · 날짜)에서 정한다 — 이미 있으면 건너뛴다.
시각은 배치가 쓰는 대로 UTC(naive)다.
"""
import hashlib
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import Alert, AlertHistory, User
from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_BATCH_RUN

SYSTEM = "system"
FAILED_LOOKBACK = timedelta(hours=48)


def _hid(prefix: str, *parts: str) -> str:
    return f"{prefix}_" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def _system_alert(app_db: Session, user_id: str) -> Alert:
    alert_id = _hid("sys", "batch", user_id)
    a = app_db.get(Alert, alert_id)
    if a is None:
        a = Alert(alert_id=alert_id, user_id=user_id, alert_type=SYSTEM, condition_type="batch", is_active=False,
                  notification_method="in_app", message="배치 상태", trigger_count=0)
        app_db.add(a)
    return a


def _kst(at: datetime) -> str:
    return (at + timedelta(hours=9)).strftime("%m/%d %H:%M")


def findings(data_db: Session, now: datetime, stale_hours: int) -> list[tuple[str, str]]:
    """알릴 일 → [(중복 막는 키, 문구)]."""
    out: list[tuple[str, str]] = []
    failed = (data_db.query(MBS_BATCH_RUN)
              .filter(MBS_BATCH_RUN.status == "failed", MBS_BATCH_RUN.started_at >= now - FAILED_LOOKBACK)
              .order_by(MBS_BATCH_RUN.started_at).all())
    for r in failed:
        why = f" — {r.message}" if r.message else ""
        out.append((f"run:{r.run_id}", f"배치 실패: {r.job} ({_kst(r.started_at)} KST){why}"[:1000]))
    if stale_hours > 0:
        last = (data_db.query(MBS_BATCH_RUN.finished_at)
                .filter(MBS_BATCH_RUN.job == "sync", MBS_BATCH_RUN.status == "success")
                .order_by(MBS_BATCH_RUN.finished_at.desc()).first())
        at = last[0] if last else None
        if at is None or now - at > timedelta(hours=stale_hours):
            since = f"마지막 반영 {_kst(at)} KST" if at else "반영 기록 없음"
            out.append((f"stale:{now.date().isoformat()}",
                        f"배치 운영 반영이 {stale_hours}시간 넘게 없습니다 ({since}) — 배치 PC 가 꺼져 있거나 로그오프됐을 수 있습니다"))
    return out


def check(app_db: Session, data_db: Optional[Session], stale_hours: int, now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """새로 남긴 이력 행. 데이터 DB 가 없거나 관리자가 없으면 아무것도 하지 않는다."""
    if data_db is None:
        return []
    admins = [u.user_id for u in app_db.query(User).filter(User.role == "admin").all()]
    if not admins:
        return []
    now = now or datetime.utcnow()
    items = findings(data_db, now, stale_hours)
    fired = []
    for user_id in admins:
        alert = None
        for key, text in items:
            hid = _hid("ahb", user_id, key)
            if app_db.get(AlertHistory, hid) is not None:
                continue
            alert = alert or _system_alert(app_db, user_id)
            h = AlertHistory(history_id=hid, alert_id=alert.alert_id, triggered_at=now, message=text, is_sent=False)
            app_db.add(h)
            alert.last_triggered = now
            alert.trigger_count = (alert.trigger_count or 0) + 1
            fired.append({**h.to_dict(), "user_id": user_id})
    if fired:
        app_db.commit()
    return fired
