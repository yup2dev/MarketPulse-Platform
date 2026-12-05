"""로컬 Fetcher(exe) — 워커 접속 · 합류 상태.

  WS  /ws/fetcher            exe 가 접속한다. 첫 메시지 hello 의 fetcher 토큰(로그인이 준 것)으로 사용자를 정한다
  GET /api/fetcher/status    내 워커가 풀에 들어와 있는가 {connected, workers: [{version, models}]} — 로그인 필요

메시지 꼴은 app/realtime.py.
"""
import asyncio
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from MarketPulsePlatform.app import auth
from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_app_sessions, get_current_user
from MarketPulsePlatform.app.realtime import Worker, get_pool
from MarketPulsePlatform.app.settings import get_settings
from MarketPulsePlatform.core.common.errors import MpError

router = APIRouter(tags=["fetcher"])

#: hello 를 기다리는 시간(초)
HELLO_TIMEOUT = 10.0
#: 정책 위반으로 닫을 때의 웹소켓 코드 (exe 는 이 코드면 토큰이 바뀔 때까지 다시 붙지 않는다)
POLICY_VIOLATION = 1008


@router.get("/api/fetcher/status")
def status(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """내 로컬 Fetcher 가 풀에 들어와 있는가."""
    workers = get_pool().workers(user.user_id)
    return {"connected": bool(workers),
            "workers": [{"version": w.version, "models": sorted(w.models)} for w in workers]}


def _user_of(token: Any) -> Optional[str]:
    """fetcher 토큰 → 활성 사용자 id. 틀리면 None."""
    if not isinstance(token, str) or not token:
        return None
    try:
        user_id = auth.read_token(token, get_settings(), auth.FETCHER)["sub"]
    except MpError:
        return None
    with get_app_sessions()() as db:
        user = db.get(User, user_id)
        return user_id if user is not None and user.is_active else None


@router.websocket("/ws/fetcher")
async def fetcher_socket(ws: WebSocket) -> None:
    await ws.accept()
    try:
        hello = await asyncio.wait_for(ws.receive_json(), HELLO_TIMEOUT)
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError, json.JSONDecodeError):
        await ws.close(code=POLICY_VIOLATION)
        return
    user_id = _user_of(hello.get("token")) if isinstance(hello, dict) and hello.get("type") == "hello" else None
    if user_id is None:
        await ws.send_json({"type": "rejected", "reason": "invalid_token"})
        await ws.close(code=POLICY_VIOLATION)
        return

    lock = asyncio.Lock()

    async def send(message: dict[str, Any]) -> None:
        async with lock:
            await ws.send_json(message)

    models = hello.get("models") if isinstance(hello.get("models"), list) else []
    worker = Worker(user_id=user_id, version=str(hello.get("version") or "?"),
                    models=frozenset(str(m) for m in models), send=send)
    pool = get_pool()
    pool.add(worker)
    try:
        await send({"type": "welcome", "user_id": user_id})
        while True:
            message = await ws.receive_json()
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind == "ping":
                await send({"type": "pong"})
            elif kind in ("result", "error"):
                pool.resolve(worker, message)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        pool.remove(worker)
