"""텔레그램 알림 — 연결(/start 코드) · 보내기 · 차단되면 끄기 · /stop. 봇 API 는 가짜로 바꾼다 (네트워크 없음)."""
import asyncio

import pytest

from MarketPulsePlatform.app import deps
from MarketPulsePlatform.app.services import alerts, telegram
from MarketPulsePlatform.core.common.errors import UnauthorizedError


@pytest.fixture
def bot(monkeypatch):
    """봇 토큰을 켜고 봇 API 를 가짜로 — 부른 (method, payload) 목록. blocked 에 chat_id 를 넣으면 그 대화로 보내기가 403."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    deps.reset()
    monkeypatch.setattr(telegram, "_bot_username", None)
    calls: list[tuple[str, dict]] = []
    blocked: set[str] = set()

    async def fake_call(method, payload=None, timeout=15):
        calls.append((method, payload or {}))
        if method == "getMe":
            return {"username": "mp_alert_bot"}
        if method == "sendMessage" and str((payload or {}).get("chat_id")) in blocked:
            raise UnauthorizedError("Forbidden: bot was blocked by the user")
        return {}

    monkeypatch.setattr(telegram, "call", fake_call)
    return calls, blocked


def _user_id(client, headers) -> str:
    me = client.get("/api/auth/me", headers=headers).json()
    return me.get("user_id") or me["user"]["user_id"]


def _start(code: str, chat_id: int = 777, username: str = "kim"):
    return {"update_id": 1, "message": {"chat": {"id": chat_id}, "from": {"username": username}, "text": f"/start {code}"}}


def test_without_bot_everything_is_off(client, login):
    h = login()
    assert client.get("/api/notify/telegram", headers=h).json()["results"] == {
        "available": False, "linked": False, "enabled": False, "label": None}
    assert client.post("/api/notify/telegram/link", headers=h).status_code == 503
    assert asyncio.run(telegram.deliver(deps.get_app_sessions(), [("u", "x")])) == 0


def test_link_send_block_and_stop(client, login, bot):
    calls, blocked = bot
    h = login()
    uid = _user_id(client, h)
    link = client.post("/api/notify/telegram/link", headers=h).json()["results"]
    assert link["url"].startswith("https://t.me/mp_alert_bot?start=") and link["expires_in"] == telegram.LINK_TTL
    code = link["url"].split("start=")[1]

    sessions = deps.get_app_sessions()
    assert "사이트" in telegram.handle_update(sessions, _start("wrong-code"))[1]      # 모르는 코드는 연결하지 않는다
    chat, reply = telegram.handle_update(sessions, _start(code))
    assert chat == 777 and "연결" in reply
    assert telegram.handle_update(sessions, _start(code))[1].startswith("MarketPulse")  # 코드는 한 번만
    state = client.get("/api/notify/telegram", headers=h).json()["results"]
    assert state == {"available": True, "linked": True, "enabled": True, "label": "@kim"}

    assert client.post("/api/notify/telegram/test", headers=h).json()["results"] == {"sent": True}
    assert asyncio.run(telegram.deliver(sessions, [(uid, "AAPL 종가가 200 이상"), ("someone-else", "x")])) == 1
    sent = [p for m, p in calls if m == "sendMessage"]
    assert sent[-1] == {"chat_id": "777", "text": "[MarketPulse] AAPL 종가가 200 이상", "disable_web_page_preview": True}

    blocked.add("777")                                                                 # 봇을 차단하면 연결을 끈다
    assert asyncio.run(telegram.deliver(sessions, [(uid, "again")])) == 0
    assert client.get("/api/notify/telegram", headers=h).json()["results"]["enabled"] is False

    blocked.clear()
    code = client.post("/api/notify/telegram/link", headers=h).json()["results"]["url"].split("start=")[1]
    telegram.handle_update(sessions, _start(code))
    assert client.get("/api/notify/telegram", headers=h).json()["results"]["enabled"] is True
    stop = {"update_id": 2, "message": {"chat": {"id": 777}, "text": "/stop"}}
    assert "껐습니다" in telegram.handle_update(sessions, stop)[1]
    assert client.get("/api/notify/telegram", headers=h).json()["results"]["enabled"] is False

    assert client.delete("/api/notify/telegram", headers=h).json()["results"]["linked"] is False


def test_link_code_expires():
    code = telegram.new_link_code("u1", now=0)
    assert telegram._take_code(code, now=telegram.LINK_TTL + 1) is None


def test_outbound_from_fired_rows():
    fired = [{"user_id": "u1", "message": "m1"}, {"message": "no user"}, {"user_id": "u2", "message": None}]
    assert alerts.outbound(fired) == [("u1", "m1"), ("u2", "")]
