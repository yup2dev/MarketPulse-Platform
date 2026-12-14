"""서버 /ws/fetcher 접속 — 토큰이 있고 웹 연동이 켜져 있는 동안 붙어 있다.

hello(토큰 · 버전 · 실행할 수 있는 모델) → welcome 이면 풀에 들어간 것. request 가 오면 runner 로 실행해 답한다.
끊기면 잠시 뒤 다시 붙는다 (최대 30초 간격). 서버가 토큰을 거절하면 토큰이 바뀔 때까지 붙지 않는다.
메시지 꼴은 서버의 app/realtime/pool.py.
"""
import asyncio
import json
import logging
import ssl
from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import urlsplit, urlunsplit

import aiohttp

from MarketPulsePlatform.core.abstract.fetcher import Fetcher
from MarketPulsePlatform.worker import __version__, runner
from MarketPulsePlatform.worker.keys import KeyStore
from MarketPulsePlatform.worker.state import State

log = logging.getLogger(__name__)

PING_EVERY = 20.0          # 프록시(nginx 60초)가 조용한 연결을 끊지 않게
MAX_PARALLEL = 4           # 동시에 실행하는 조회 수
POLICY_VIOLATION = 1008    # 서버가 토큰을 거절할 때의 닫기 코드


def ssl_context() -> ssl.SSLContext:
    """서버 인증서 확인 — certifi 묶음으로. Windows 의 OpenSSL 은 시스템 저장소에 새 루트(ISRG Root YE · X2)가 없으면
    만료된 교차 서명으로 체인을 만들어 'certificate has expired' 로 실패한다 (브라우저는 괜찮아도)."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def socket_url(backend: str) -> str:
    """https://api.example.com → wss://api.example.com/ws/fetcher"""
    parts = urlsplit(backend.rstrip("/"))
    scheme = {"https": "wss", "http": "ws"}.get(parts.scheme, parts.scheme)
    return urlunsplit((scheme, parts.netloc, parts.path + "/ws/fetcher", "", ""))


class Link:
    """서버 연결 하나 — 상태(state)가 바뀌면 changed 로 다시 붙는다."""

    def __init__(self, state: State, state_path: Path, fetchers: Mapping[str, type[Fetcher]],
                 keys: Optional[KeyStore] = None) -> None:
        self.state = state
        self.keys = keys
        self.state_path = state_path
        self.fetchers = fetchers
        self.connected = False
        self.rejected_token: Optional[str] = None
        self.changed = asyncio.Event()
        self._slots = asyncio.Semaphore(MAX_PARALLEL)

    # ── 화면(local_api)이 바꾸는 것 ──────────────────────────
    def update(self, **values: Any) -> None:
        for k, v in values.items():
            setattr(self.state, k, v)
        self.state.save(self.state_path)
        self.changed.set()

    def status(self) -> dict[str, Any]:
        return {"linked": self.state.linked, "connected": self.connected,
                "logged_in": bool(self.state.token), "backend": self.state.backend}

    # ── 접속 고리 ─────────────────────────────────────────────
    async def run_forever(self) -> None:
        delay = 1.0
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl_context())) as http:
            while True:
                self.changed.clear()
                token, backend = self.state.token, self.state.backend
                if not (self.state.linked and token and backend) or token == self.rejected_token:
                    await self.changed.wait()
                    continue
                try:
                    joined = await self._session(http, token, backend)
                    delay = 1.0 if joined else delay
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
                    log.warning("서버 연결 실패 (%s). %d초 뒤 다시 붙습니다", exc, int(delay))
                finally:
                    self.connected = False
                if self.changed.is_set():
                    continue
                try:
                    await asyncio.wait_for(self.changed.wait(), delay)
                except asyncio.TimeoutError:
                    pass
                delay = min(delay * 2, 30.0)

    async def _session(self, http: aiohttp.ClientSession, token: str, backend: str) -> bool:
        url = socket_url(backend)
        async with http.ws_connect(url, heartbeat=None, timeout=aiohttp.ClientWSTimeout(ws_close=10)) as ws:
            await ws.send_json({"type": "hello", "token": token, "version": __version__, "models": sorted(self.fetchers)})
            first = await ws.receive(timeout=15)
            if first.type != aiohttp.WSMsgType.TEXT or json.loads(first.data).get("type") != "welcome":
                if ws.close_code == POLICY_VIOLATION or (first.type == aiohttp.WSMsgType.TEXT and "rejected" in first.data):
                    log.warning("서버가 토큰을 거절했습니다. 웹에서 다시 로그인하면 이어집니다")
                    self.rejected_token = token
                return False
            self.connected = True
            log.info("서버에 연결됐습니다: %s (모델 %d개)", backend, len(self.fetchers))
            pinger = asyncio.create_task(self._ping(ws))
            watcher = asyncio.create_task(self.changed.wait())
            tasks: set[asyncio.Task] = set()
            try:
                while True:
                    receive = asyncio.create_task(ws.receive())
                    done, _ = await asyncio.wait({receive, watcher}, return_when=asyncio.FIRST_COMPLETED)
                    if watcher in done:          # 토큰 · 백엔드 · 스위치가 바뀌었다 — 끊고 다시
                        receive.cancel()
                        return True
                    msg = receive.result()
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        return True
                    message = json.loads(msg.data)
                    if message.get("type") == "request":
                        task = asyncio.create_task(self._answer(ws, message))
                        tasks.add(task)
                        task.add_done_callback(tasks.discard)
            finally:
                pinger.cancel()
                watcher.cancel()
                for task in tasks:
                    task.cancel()
                log.info("서버 연결이 끊겼습니다")

    async def _answer(self, ws: aiohttp.ClientWebSocketResponse, message: dict[str, Any]) -> None:
        async with self._slots:
            log.info("요청 %s/%s", message.get("provider"), message.get("model"))
            reply = await runner.run(self.fetchers, message, self.keys)
        if not ws.closed:
            await ws.send_str(json.dumps(reply, ensure_ascii=False))

    @staticmethod
    async def _ping(ws: aiohttp.ClientWebSocketResponse) -> None:
        while not ws.closed:
            await asyncio.sleep(PING_EVERY)
            await ws.send_json({"type": "ping"})
