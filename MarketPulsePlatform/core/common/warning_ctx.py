"""요청 범위 경고 수집 — contextvars 로 한 요청 안의 add_warning 을 모은다.

asyncio.to_thread 는 컨텍스트를 복사하므로 워커 스레드에서 부른 add_warning 도 같은 목록에 쌓인다.
"""
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional

from MarketPulsePlatform.core.common.errors import MpWarning

log = logging.getLogger(__name__)
_bucket: ContextVar[Optional[list[MpWarning]]] = ContextVar("warning_bucket", default=None)


def add_warning(message: str, category: str = "MpWarning") -> None:
    """지금 요청의 경고 목록에 한 줄 더한다. 요청 밖이면 로그로만 남긴다."""
    bucket = _bucket.get()
    if bucket is None:
        log.warning("%s: %s", category, message)
        return
    bucket.append(MpWarning(category=category, message=message))


@contextmanager
def collect_warnings() -> Iterator[list[MpWarning]]:
    """with 블록 안에서 쌓인 경고를 목록으로 돌려준다."""
    token = _bucket.set([])
    try:
        yield _bucket.get()  # type: ignore[misc]
    finally:
        _bucket.reset(token)
