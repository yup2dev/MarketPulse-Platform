"""로컬 Fetcher 워커 풀 — LocalExtractor 의 통로 (core.query.extract.LocalBridge).

사용자 PC 의 Fetcher(exe)가 /ws/fetcher 로 접속해 자기 사용자의 풀에 들어온다 (app/api/fetcher.py).
target=local 조회가 오면 그 사용자의 워커 하나에 요청을 보내고 답을 기다린다.

메시지 (JSON 한 줄씩)
  워커 → 서버  hello   {"type": "hello", "token": fetcher 토큰, "version": "1.0.0", "models": ["yahoo/EquityQuote", …]}
               result  {"type": "result", "id": 요청 id, "data": 원본 행}
               error   {"type": "error", "id": 요청 id, "error": {"code", "message", "status_code", …}}
               ping    {"type": "ping"}                  — 프록시가 조용한 연결을 끊지 않게
  서버 → 워커  welcome {"type": "welcome", "user_id"}
               request {"type": "request", "id", "provider", "model", "query": 표준 이름의 JSON 값}
               pong    {"type": "pong"}

키는 보내지 않는다. 결과 검증(transform_data) · 캐시는 서버가 한다.
"""
import asyncio
import itertools
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from MarketPulsePlatform.core.common.errors import (
    FetcherOfflineError, FetcherOutdatedError, FetcherTimeoutError, MpError,
)

#: 워커가 답할 때까지 기다리는 시간(초) — yfinance 재무제표 같은 느린 조회도 들어오게
CALL_TIMEOUT = 60.0


@dataclass(eq=False)
class Worker:
    """접속한 Fetcher 하나."""

    user_id: str
    version: str
    models: frozenset[str]
    send: Callable[[dict[str, Any]], Awaitable[None]]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    pending: dict[str, asyncio.Future] = field(default_factory=dict)

    def can_run(self, provider: str, model: str) -> bool:
        return f"{provider}/{model}" in self.models

    def close(self) -> None:
        """연결이 끊겼다 — 기다리던 요청은 fetcher_offline 으로 끝낸다."""
        for future in self.pending.values():
            if not future.done():
                future.set_exception(FetcherOfflineError("", "", "로컬 Fetcher 연결이 끊겼습니다."))
        self.pending.clear()


class FetcherPool:
    """사용자별 워커 목록. 같은 사용자가 Fetcher 를 여럿 띄우면 돌아가며 쓴다."""

    def __init__(self, timeout: float = CALL_TIMEOUT) -> None:
        self.timeout = timeout
        self._workers: dict[str, list[Worker]] = {}
        self._turn = itertools.count()

    # ── 접속 · 해제 (app/api/fetcher.py 의 웹소켓) ────────────
    def add(self, worker: Worker) -> None:
        self._workers.setdefault(worker.user_id, []).append(worker)

    def remove(self, worker: Worker) -> None:
        workers = self._workers.get(worker.user_id, [])
        if worker in workers:
            workers.remove(worker)
        if not workers:
            self._workers.pop(worker.user_id, None)
        worker.close()

    def workers(self, user_id: str) -> list[Worker]:
        return list(self._workers.get(user_id, ()))

    def resolve(self, worker: Worker, message: dict[str, Any]) -> None:
        """워커의 result · error 를 기다리던 요청에 넘긴다. 모르는 id(시간이 지나 버린 요청)는 버린다."""
        future = worker.pending.pop(str(message.get("id")), None)
        if future is None or future.done():
            return
        if message.get("type") == "result":
            future.set_result(message.get("data"))
            return
        err = message.get("error") or {}
        detail = {k: v for k, v in err.items() if k not in ("code", "message", "status_code")}
        future.set_exception(MpError(str(err.get("message") or "로컬 Fetcher 오류"),
                                     status_code=int(err.get("status_code") or 502),
                                     code=str(err.get("code") or "upstream_error"), **detail))

    # ── LocalBridge ─────────────────────────────────────────
    async def call(self, user_id: str, provider: str, model: str, query: dict[str, Any]) -> Any:
        workers = self.workers(user_id)
        if not workers:
            raise FetcherOfflineError(provider, model)
        able = [w for w in workers if w.can_run(provider, model)]
        if not able:
            raise FetcherOutdatedError(f"로컬 Fetcher(버전 {workers[0].version})가 {provider}/{model} 을 모릅니다. 업데이트하세요.",
                                       provider=provider, model=model)
        worker = able[next(self._turn) % len(able)]
        request_id = uuid.uuid4().hex
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        worker.pending[request_id] = future
        try:
            await worker.send({"type": "request", "id": request_id, "provider": provider, "model": model, "query": query})
            return await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError:
            raise FetcherTimeoutError(f"로컬 Fetcher 가 {int(self.timeout)}초 안에 답하지 않았습니다.",
                                      provider=provider, model=model) from None
        except FetcherOfflineError:
            raise FetcherOfflineError(provider, model, "로컬 Fetcher 연결이 끊겼습니다.") from None
        finally:
            worker.pending.pop(request_id, None)


_pool: Optional[FetcherPool] = None


def get_pool() -> FetcherPool:
    """프로세스 하나에 풀 하나 (uvicorn 워커가 하나라서 — 여럿이면 접속한 프로세스만 그 워커를 안다)."""
    global _pool
    if _pool is None:
        _pool = FetcherPool()
    return _pool


def reset_pool() -> None:
    """테스트 · 설정 바꾼 뒤 — 다음 get_pool() 이 빈 풀을 만든다."""
    global _pool
    _pool = None
