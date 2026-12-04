"""동기 코드에서 코루틴 돌리기 — 동기 조회(fetch_data_sync · execute_sync)가 비동기 단계를 부를 때 쓴다.

    run_sync(lambda: some_coroutine())

  - 이 스레드에 돌고 있는 이벤트 루프가 없으면 asyncio.run 으로 (배치 · 스크립트 · exe).
  - 이미 루프가 돌고 있으면(노트북 · async 함수 안에서 동기 API 를 부른 경우) 다른 스레드에 루프를 띄워 돌리고 기다린다.
    이때 부른 쪽 루프는 끝날 때까지 멈춘다 — async 코드에서는 동기 API 대신 비동기 API 를 쓴다.
코루틴은 '만드는 함수' 로 받는다 — 어느 루프에서 돌지 정해진 뒤에 만들어야 하기 때문이다.
"""
import asyncio
import contextvars
from concurrent.futures import ThreadPoolExecutor
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")


def run_sync(make: Callable[[], Awaitable[T]]) -> T:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_await(make))
    ctx = contextvars.copy_context()   # 경고 수집 같은 요청 범위 값을 다른 스레드로 넘긴다
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="run_sync") as pool:
        return pool.submit(ctx.run, asyncio.run, _await(make)).result()


async def _await(make: Callable[[], Awaitable[T]]) -> T:
    return await make()
