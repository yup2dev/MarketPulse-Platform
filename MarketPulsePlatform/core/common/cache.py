"""캐시 저장소 — 값을 잠깐 보관한다. 무엇을 · 얼마나 캐시할지는 여기서 정하지 않는다 (core.query.caching).

    Cache        인터페이스 — get · set · lock · invalidate_prefix
    NullCache    아무것도 저장하지 않는다 (기본 — REDIS_URL 이 없을 때)
    MemoryCache  프로세스 메모리 (테스트 · 단일 프로세스 개발용)
    RedisCache   Redis (운영)

값은 JSON 으로 바꿀 수 있는 dict 다.
lock(key) 은 같은 키를 동시에 채우려는 요청을 한 줄로 세운다 (캐시가 빈 순간 원본 조회가 몰리지 않게).
잠금을 못 얻어도(시간 초과 · 장애) 막지 않고 False 로 진행한다 — 캐시는 빠르게 하려는 것이지 조회를 막는 것이 아니다.

RedisCache 는 Redis 장애를 '캐시 없음' 으로 취급한다 (경고 로그만 남기고 조회는 계속된다).
"""
import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncContextManager, AsyncIterator, Callable, Optional, Protocol

log = logging.getLogger(__name__)

Value = dict[str, Any]


class Cache(Protocol):
    async def get(self, key: str) -> Optional[Value]:
        """없거나 만료됐으면 None."""
        ...

    async def set(self, key: str, value: Value, ttl: int) -> None:
        """ttl 초 동안 보관한다."""
        ...

    def lock(self, key: str) -> AsyncContextManager[bool]:
        """같은 키의 채우기를 한 줄로 세운다. 잠금을 얻었으면 True."""
        ...

    async def ping(self) -> Optional[bool]:
        """연결 상태 — 쓰는 캐시가 없으면 None (헬스 체크용)."""
        ...

    async def invalidate_prefix(self, prefix: str) -> int:
        """prefix 로 시작하는 키를 지운다 (운영자용). 지운 개수."""
        ...


class NullCache:
    """캐시 없음."""

    async def get(self, key: str) -> Optional[Value]:
        return None

    async def set(self, key: str, value: Value, ttl: int) -> None:
        return None

    @asynccontextmanager
    async def lock(self, key: str) -> AsyncIterator[bool]:
        yield False

    async def ping(self) -> Optional[bool]:
        return None

    async def invalidate_prefix(self, prefix: str) -> int:
        return 0


class MemoryCache:
    """프로세스 메모리 캐시 — 테스트 · 개발용. 프로세스가 여러 개면 서로 공유하지 않는다."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._items: dict[str, tuple[float, str]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, key: str) -> Optional[Value]:
        item = self._items.get(key)
        if item is None:
            return None
        expires, raw = item
        if expires <= self._clock():
            self._items.pop(key, None)
            return None
        return json.loads(raw)

    async def set(self, key: str, value: Value, ttl: int) -> None:
        self._items[key] = (self._clock() + ttl, json.dumps(value, ensure_ascii=False))

    @asynccontextmanager
    async def lock(self, key: str) -> AsyncIterator[bool]:
        async with self._locks.setdefault(key, asyncio.Lock()):
            yield True

    async def ping(self) -> Optional[bool]:
        return True

    async def invalidate_prefix(self, prefix: str) -> int:
        keys = [k for k in self._items if k.startswith(prefix)]
        for k in keys:
            del self._items[k]
        return len(keys)


class RedisCache:
    """Redis 캐시. 잠금은 SET NX PX (만료가 있는 잠금 키) — 잠근 프로세스가 죽어도 lock_timeout 뒤 풀린다."""

    def __init__(self, client: Any, *, lock_timeout: float = 30, wait_timeout: float = 10, poll_interval: float = 0.05) -> None:
        self._client = client
        self.lock_timeout = lock_timeout
        self.wait_timeout = wait_timeout
        self.poll_interval = poll_interval

    @classmethod
    def from_url(cls, url: str, **kwargs: Any) -> "RedisCache":
        from redis.asyncio import Redis  # 캐시를 쓸 때만 필요하다 (pip install ".[cache]")

        return cls(Redis.from_url(url), **kwargs)

    async def get(self, key: str) -> Optional[Value]:
        try:
            raw = await self._client.get(key)
        except Exception as exc:  # 장애 → 캐시 없음
            log.warning("캐시 읽기 실패 — 원본 조회로 진행 (%s): %s", key, exc)
            return None
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            log.warning("캐시 값이 깨졌다 — 무시 (%s)", key)
            return None

    async def set(self, key: str, value: Value, ttl: int) -> None:
        try:
            await self._client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
        except Exception as exc:
            log.warning("캐시 쓰기 실패 (%s): %s", key, exc)

    async def ping(self) -> Optional[bool]:
        try:
            return bool(await self._client.ping())
        except Exception as exc:
            log.warning("캐시 연결 확인 실패: %s", exc)
            return False

    async def invalidate_prefix(self, prefix: str) -> int:
        """SCAN 으로 찾아 지운다 (KEYS 는 Redis 를 막는다). 장애면 0."""
        count = 0
        try:
            async for key in self._client.scan_iter(match=f"{prefix}*", count=500):
                count += await self._client.delete(key)
        except Exception as exc:
            log.warning("캐시 비우기 실패 (%s*): %s", prefix, exc)
        return count

    @asynccontextmanager
    async def lock(self, key: str) -> AsyncIterator[bool]:
        name = f"{key}:lock"
        token = uuid.uuid4().hex
        acquired = await self._acquire(name, token)
        try:
            yield acquired
        finally:
            if acquired:
                await self._release(name, token)

    async def _acquire(self, name: str, token: str) -> bool:
        deadline = time.monotonic() + self.wait_timeout
        try:
            while True:
                if await self._client.set(name, token, nx=True, px=int(self.lock_timeout * 1000)):
                    return True
                if time.monotonic() >= deadline:
                    log.info("캐시 잠금 대기 시간 초과 — 잠금 없이 진행 (%s)", name)
                    return False
                await asyncio.sleep(self.poll_interval)
        except Exception as exc:
            log.warning("캐시 잠금 실패 — 잠금 없이 진행 (%s): %s", name, exc)
            return False

    async def _release(self, name: str, token: str) -> None:
        try:
            held = await self._client.get(name)
            if held in (token, token.encode()):  # 내 잠금일 때만 푼다 (만료 뒤 남이 잡은 잠금은 건드리지 않는다)
                await self._client.delete(name)
        except Exception as exc:
            log.warning("캐시 잠금 해제 실패 (%s): %s", name, exc)
