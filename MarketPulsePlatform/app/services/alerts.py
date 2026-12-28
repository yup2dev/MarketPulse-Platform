"""가격 알림 검사 — 켜진 알림마다 마지막 적재일 시세로 조건을 보고, 맞으면 이력을 남기고 알림을 끈다 (한 번 울리는 알림).

    condition_type    price_above (종가 ≥ 기준) · price_below (종가 ≤ 기준)
                      change_up (등락률 ≥ +기준 %) · change_down (등락률 ≤ −기준 %)

언제 보나: 앱이 떠 있는 동안 ALERT_CHECK_MINUTES(기본 15분)마다 전체 · 사용자가 알림 목록을 열 때 그 사용자 것.
시세는 배치가 하루 한 번 적재한다 — 같은 값으로 여러 번 봐도 알림은 한 번 울리고 꺼진다.
알림은 화면 안(머리줄 종)에 남고, 텔레그램을 연결한 사용자에게는 그쪽으로도 보낸다 (services.telegram.deliver).
이력의 is_sent 는 '사용자가 봤다' 로 쓴다 (안 본 알림 = 머리줄 종 배지). 울린 행(fired)에는 받을 user_id 가 붙는다.
"""
import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import Alert, AlertHistory
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import last_quotes

log = logging.getLogger(__name__)

CONDITIONS = {
    "price_above": "종가가 {v:,g} 이상",
    "price_below": "종가가 {v:,g} 이하",
    "change_up": "하루 등락률이 +{v:g}% 이상",
    "change_down": "하루 등락률이 −{v:g}% 이하",
}


def met(condition: str, threshold: float, quote: dict[str, Any]) -> Optional[float]:
    """조건이 맞으면 그 값(종가 · 등락률), 아니면 None."""
    price, change = quote.get("price"), quote.get("change_pct")
    if condition == "price_above" and price is not None and price >= threshold:
        return price
    if condition == "price_below" and price is not None and price <= threshold:
        return price
    if condition == "change_up" and change is not None and change >= abs(threshold):
        return change
    if condition == "change_down" and change is not None and change <= -abs(threshold):
        return change
    return None


def describe(alert: Alert) -> str:
    v = float(alert.threshold_value or 0)
    return CONDITIONS.get(alert.condition_type or "", alert.condition_type or "").format(v=abs(v) if "change" in (alert.condition_type or "") else v)


def check(app_db: Session, data_db: Optional[Session], user_id: Optional[str] = None) -> list[dict[str, Any]]:
    """켜진 알림을 검사 → 새로 울린 이력 행. user_id 가 있으면 그 사용자 것만."""
    q = app_db.query(Alert).filter(Alert.is_active.is_(True), Alert.ticker_cd.isnot(None))
    if user_id:
        q = q.filter(Alert.user_id == user_id)
    alerts = q.all()
    if not alerts or data_db is None:
        return []
    quotes = last_quotes(data_db, {a.ticker_cd for a in alerts})
    fired = []
    now = datetime.utcnow()
    for a in alerts:
        quote = quotes.get(a.ticker_cd, {})
        value = met(a.condition_type or "", float(a.threshold_value or 0), quote)
        if value is None:
            continue
        name = quote.get("name") or a.ticker_cd
        text = f"{name}({a.ticker_cd}) {describe(a)} — {quote.get('date') or ''} 기준 " + (
            f"{value:+.2f}%" if "change" in (a.condition_type or "") else f"{value:,g}")
        h = AlertHistory(history_id=f"ah_{uuid.uuid4().hex[:16]}", alert_id=a.alert_id, triggered_at=now,
                         triggered_value=value, message=(a.message + " · " if a.message else "") + text, is_sent=False)
        app_db.add(h)
        a.is_active = False
        a.last_triggered = now
        a.trigger_count = (a.trigger_count or 0) + 1
        fired.append({**h.to_dict(), "user_id": a.user_id})
    app_db.commit()
    return fired


def outbound(fired: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """울린 이력 → 화면 밖으로 보낼 [(user_id, 글)]."""
    return [(f["user_id"], f.get("message") or "") for f in fired if f.get("user_id")]


async def alert_loop(app_sessions: Callable[[], Any], data_sessions: Optional[Callable[[], Any]], minutes: int,
                     batch_stale_hours: int = 0) -> None:
    """앱이 떠 있는 동안 minutes(설정 ALERT_CHECK_MINUTES)마다 전체 알림 검사. 0 이면 돌지 않는다.
    같은 주기에 배치 상태(services.batch_health)도 본다 — 관리자 알림."""
    from MarketPulsePlatform.app.services import batch_health, telegram

    if not minutes or data_sessions is None:
        return

    def once() -> list[dict[str, Any]]:
        with app_sessions() as app_db, data_sessions() as data_db:
            fired = check(app_db, data_db)
            try:
                fired += batch_health.check(app_db, data_db, batch_stale_hours)
            except Exception:   # 배치 표가 없는 DB 등 — 가격 알림은 계속
                app_db.rollback()
                log.exception("batch health check failed")
            return fired

    while True:
        await asyncio.sleep(minutes * 60)
        try:
            fired = await asyncio.to_thread(once)
            if fired:
                log.info("alerts fired: %d", len(fired))
                await telegram.deliver(app_sessions, outbound(fired))
        except Exception:   # 검사 하나가 실패해도 루프는 계속
            log.exception("alert check failed")
