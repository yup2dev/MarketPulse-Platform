"""로그인 시도 제한 — 비밀번호 대입을 막는다.

같은 (클라이언트 IP, 이메일)에서 WINDOW 초 안에 MAX_FAILURES 번 틀리면, 가장 오래된 실패가 창 밖으로 나갈 때까지
로그인을 429 로 거절한다(Retry-After). 맞게 로그인하면 그 키의 실패 기록을 지운다.

IP 만으로 세지 않는다 — 서버가 프록시 헤더를 쓰지 않으므로 프록시 · NAT 뒤 사용자 전체가 같은 IP 로 보일 수 있다.
이메일만으로도 세지 않는다 — 남의 이메일로 일부러 틀려 그 계정을 잠그기 쉬워진다.

프로세스 메모리에 둔다 (uvicorn 워커 하나 기준). 워커가 여럿이면 워커마다 따로 센다.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Dict, Optional

MAX_FAILURES = 5
WINDOW = 15 * 60  # 초

_lock = threading.Lock()
_failures: Dict[str, Deque[float]] = {}


def key_for(client_ip: Optional[str], email: str) -> str:
    return f"{client_ip or '-'}|{(email or '').strip().lower()}"


def _prune(q: Deque[float], now: float) -> None:
    while q and now - q[0] >= WINDOW:
        q.popleft()


def retry_after(key: str, now: Optional[float] = None) -> int:
    """막혀 있으면 남은 초(1 이상), 아니면 0."""
    now = time.monotonic() if now is None else now
    with _lock:
        q = _failures.get(key)
        if not q:
            return 0
        _prune(q, now)
        if len(q) < MAX_FAILURES:
            if not q:
                _failures.pop(key, None)
            return 0
        return max(1, int(WINDOW - (now - q[0])) + 1)


def record_failure(key: str, now: Optional[float] = None) -> None:
    now = time.monotonic() if now is None else now
    with _lock:
        q = _failures.setdefault(key, deque())
        _prune(q, now)
        q.append(now)


def reset(key: str) -> None:
    with _lock:
        _failures.pop(key, None)


def clear_all() -> None:
    """테스트용."""
    with _lock:
        _failures.clear()
