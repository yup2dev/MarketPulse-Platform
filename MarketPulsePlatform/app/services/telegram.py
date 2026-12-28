"""텔레그램 알림 — 알림 벨에 남는 이력(가격 알림 · 배치 상태)을 연결한 사용자의 텔레그램으로도 보낸다.

봇은 하나다 (운영자 키 TELEGRAM_BOT_TOKEN). 없으면 이 모듈은 아무것도 하지 않는다 (enabled() 가 False).

연결
  1. 화면이 POST /api/notify/telegram/link → 일회용 코드(LINK_TTL 초)와 https://t.me/<봇>?start=<코드>
  2. 사용자가 그 링크로 봇과 대화를 시작하면 텔레그램이 '/start <코드>' 를 보낸다
  3. poll_loop 가 getUpdates(롱 폴링 — 웹훅 없음)로 받아 코드의 사용자에 chat_id 를 적는다 (user_notify_channels)
  봇에게 /stop 을 보내면 그 대화의 알림을 끈다. 봇을 차단하면(보내기 403) 그 연결을 끈다.

코드는 프로세스 메모리에 둔다 (uvicorn 워커 하나 기준). 배포로 컨테이너가 바뀌는 사이에 두 프로세스가 getUpdates 를 부르면
텔레그램이 409 로 하나를 거절한다 — 잠깐 쉬고 다시 부른다.
"""
import asyncio
import logging
import secrets
import time
from datetime import datetime
from typing import Any, Callable, Iterable, Optional

from MarketPulsePlatform.app.db.orm import UserNotifyChannel
from MarketPulsePlatform.app.settings import get_settings
import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common.errors import UnauthorizedError

log = logging.getLogger(__name__)

CHANNEL = "telegram"
API = "https://api.telegram.org"
LINK_TTL = 30 * 60          # 초
POLL_TIMEOUT = 25           # getUpdates 롱 폴링 (초)
MAX_TEXT = 3500             # sendMessage 는 4096 자까지

_codes: dict[str, tuple[str, float]] = {}    # 코드 → (user_id, 만료 monotonic)
_bot_username: Optional[str] = None


def enabled() -> bool:
    return bool(get_settings().telegram_bot_token)


async def call(method: str, payload: Optional[dict[str, Any]] = None, timeout: float = 15) -> Any:
    """봇 API 한 번 → result. 토큰은 주소에 들어가므로 오류 글에 주소를 싣지 않는다."""
    token = get_settings().telegram_bot_token
    body = await http.amake_json_request(f"{API}/bot{token}/{method}", method="POST", json_body=payload or {}, timeout=timeout)
    if not isinstance(body, dict) or not body.get("ok"):
        raise RuntimeError(f"telegram {method}: {body.get('description') if isinstance(body, dict) else body}")
    return body.get("result")


async def bot_username() -> Optional[str]:
    global _bot_username
    if _bot_username is None and enabled():
        me = await call("getMe")
        _bot_username = (me or {}).get("username")
    return _bot_username


# ── 연결 ────────────────────────────────────────────────────
def new_link_code(user_id: str, now: Optional[float] = None) -> str:
    now = time.monotonic() if now is None else now
    for code, (_, exp) in list(_codes.items()):
        if exp <= now:
            del _codes[code]
    code = secrets.token_urlsafe(12)
    _codes[code] = (user_id, now + LINK_TTL)
    return code


def _take_code(code: str, now: Optional[float] = None) -> Optional[str]:
    now = time.monotonic() if now is None else now
    hit = _codes.pop(code, None)
    return hit[0] if hit and hit[1] > now else None


def channel(app_db: Any, user_id: str) -> Optional[UserNotifyChannel]:
    return app_db.get(UserNotifyChannel, (user_id, CHANNEL))


def _label(chat: dict[str, Any], sender: dict[str, Any]) -> str:
    if sender.get("username"):
        return f"@{sender['username']}"
    name = " ".join(x for x in (sender.get("first_name"), sender.get("last_name")) if x)
    return name or str(chat.get("id"))


def handle_update(app_sessions: Callable[[], Any], update: dict[str, Any], now: Optional[float] = None) -> Optional[tuple[int, str]]:
    """받은 메시지 하나 → (답할 chat_id, 답) 또는 None. /start <코드> 연결 · /stop 끄기."""
    msg = update.get("message") or {}
    chat, text = msg.get("chat") or {}, (msg.get("text") or "").strip()
    chat_id = chat.get("id")
    if chat_id is None or not text.startswith("/"):
        return None
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    with app_sessions() as db:
        if cmd == "/start":
            user_id = _take_code(arg.strip(), now) if arg.strip() else None
            if not user_id:   # 로그 레벨은 WARNING 이 기본이라 연결 실패 · 성공을 warning 으로 남긴다 (코드는 싣지 않는다)
                log.warning("telegram /start without a valid link code (%s)", "expired or unknown" if arg.strip() else "no code")
                return chat_id, ("링크가 만료됐거나 잘못됐어요. 사이트의 포트폴리오 › 알림에서 '연결'을 다시 누르고 새 링크로 열어 주세요 (30분 동안 유효)."
                                 if arg.strip() else
                                 "MarketPulse 알림 봇입니다. 연결하려면 사이트의 포트폴리오 › 알림에서 '연결'을 눌러 그 링크로 열어 주세요.")
            row = channel(db, user_id)
            stamp = datetime.utcnow()
            if row is None:
                row = UserNotifyChannel(user_id=user_id, channel=CHANNEL, target=str(chat_id), created_at=stamp)
                db.add(row)
            row.target, row.label, row.enabled, row.updated_at = str(chat_id), _label(chat, msg.get("from") or {}), True, stamp
            db.commit()
            log.warning("telegram linked a chat for user %s", user_id)
            return chat_id, "연결했습니다. 가격 알림이 울리면 여기로도 보내 드릴게요. 그만 받으려면 /stop"
        if cmd == "/stop":
            rows = db.query(UserNotifyChannel).filter(UserNotifyChannel.channel == CHANNEL,
                                                      UserNotifyChannel.target == str(chat_id)).all()
            for row in rows:
                row.enabled, row.updated_at = False, datetime.utcnow()
            db.commit()
            return chat_id, "알림을 껐습니다. 다시 받으려면 사이트에서 다시 연결해 주세요."
    return None


async def poll_loop(app_sessions: Callable[[], Any]) -> None:
    """앱이 떠 있는 동안 봇 메시지를 받는다. 토큰이 없으면 바로 끝난다."""
    if not enabled():
        return
    offset = 0
    while True:
        try:
            updates = await call("getUpdates", {"offset": offset, "timeout": POLL_TIMEOUT, "allowed_updates": ["message"]},
                                 timeout=POLL_TIMEOUT + 10)
            for u in updates or []:
                offset = max(offset, int(u.get("update_id", 0)) + 1)
                reply = await asyncio.to_thread(handle_update, app_sessions, u)
                if reply:
                    await call("sendMessage", {"chat_id": reply[0], "text": reply[1]})
        except asyncio.CancelledError:
            raise
        except Exception as exc:     # 409(다른 프로세스가 받는 중) · 네트워크 — 쉬고 다시
            log.warning("telegram getUpdates failed: %s", exc)
            await asyncio.sleep(10)


# ── 보내기 ──────────────────────────────────────────────────
async def send(chat_id: str, text: str) -> bool:
    """보냈으면 True. 봇이 차단됐으면 UnauthorizedError 를 그대로 올린다 (부르는 쪽이 연결을 끈다)."""
    await call("sendMessage", {"chat_id": chat_id, "text": text[:MAX_TEXT], "disable_web_page_preview": True})
    return True


async def deliver(app_sessions: Callable[[], Any], items: Iterable[tuple[str, str]]) -> int:
    """[(user_id, 글)] → 텔레그램을 연결해 켜 둔 사용자에게 보낸다. 보낸 개수. 실패는 로그만 (알림 벨에는 이미 있다)."""
    items = [(u, t) for u, t in items if u and t]
    if not items or not enabled():
        return 0

    def targets() -> dict[str, str]:
        with app_sessions() as db:
            rows = (db.query(UserNotifyChannel)
                    .filter(UserNotifyChannel.channel == CHANNEL, UserNotifyChannel.enabled.is_(True),
                            UserNotifyChannel.user_id.in_({u for u, _ in items})).all())
            return {r.user_id: r.target for r in rows}

    def disable(user_id: str) -> None:
        with app_sessions() as db:
            row = channel(db, user_id)
            if row is not None:
                row.enabled, row.updated_at = False, datetime.utcnow()
                db.commit()

    chats = await asyncio.to_thread(targets)
    sent = 0
    for user_id, text in items:
        chat_id = chats.get(user_id)
        if not chat_id:
            continue
        try:
            await send(chat_id, f"[MarketPulse] {text}")
            sent += 1
        except UnauthorizedError:       # 403 — 사용자가 봇을 차단했다
            log.info("telegram blocked by user %s — channel disabled", user_id)
            chats.pop(user_id, None)
            await asyncio.to_thread(disable, user_id)
        except Exception as exc:
            log.warning("telegram send failed (%s): %s", user_id, exc)
    return sent
