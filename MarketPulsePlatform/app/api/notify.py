"""화면 밖 알림 연결 — 지금은 텔레그램 하나. /api/notify. 같은 모양 {results, provider, extra}.

  GET    /telegram         {available(서버에 봇이 있나), linked, enabled, label}
  POST   /telegram/link    {url, expires_in} — 그 링크로 봇과 대화를 시작하면 연결된다 (app/services/telegram)
  POST   /telegram/test    연결한 대화로 시험 메시지
  DELETE /telegram         연결을 지운다

봇이 없으면(TELEGRAM_BOT_TOKEN 없음) available=false 이고 link · test 는 503 telegram_unavailable.
"""
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.app.services import telegram
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/notify", tags=["notify"])

PROVIDER = "notify"


class TelegramUnavailable(MpError):
    status_code = 503
    code = "telegram_unavailable"


def _need_bot() -> None:
    if not telegram.enabled():
        raise TelegramUnavailable("서버에 텔레그램 봇이 설정돼 있지 않습니다")


def _state(db: Session, user_id: str) -> dict[str, Any]:
    if not telegram.enabled():   # 봇이 없으면 표를 읽지 않는다 (user_notify_channels 가 아직 없는 DB 도 그대로 돈다)
        return {"available": False, "linked": False, "enabled": False, "label": None}
    row = telegram.channel(db, user_id)
    return {"available": telegram.enabled(), "linked": row is not None, "enabled": bool(row and row.enabled),
            "label": row.label if row else None}


@router.get("/telegram")
def telegram_state(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=_state(db, user.user_id), provider=PROVIDER)


@router.post("/telegram/link")
async def telegram_link(user: User = Depends(get_current_user)) -> MpResponse:
    _need_bot()
    name = await telegram.bot_username()
    if not name:
        raise TelegramUnavailable("텔레그램 봇 이름을 알 수 없습니다")
    code = telegram.new_link_code(user.user_id)
    return MpResponse(results={"url": f"https://t.me/{name}?start={code}", "bot": name, "expires_in": telegram.LINK_TTL},
                      provider=PROVIDER)


@router.post("/telegram/test")
async def telegram_test(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    _need_bot()
    row = telegram.channel(db, user.user_id)
    if row is None or not row.enabled:
        raise NotFoundError("연결된 텔레그램이 없습니다")
    await telegram.send(row.target, "[MarketPulse] 시험 메시지입니다. 알림이 울리면 이렇게 받아요.")
    return MpResponse(results={"sent": True}, provider=PROVIDER)


@router.delete("/telegram")
def telegram_unlink(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    row = telegram.channel(db, user.user_id)
    if row is not None:
        db.delete(row)
        db.commit()
    return MpResponse(results=_state(db, user.user_id), provider=PROVIDER)
