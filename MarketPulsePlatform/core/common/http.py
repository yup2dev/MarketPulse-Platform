"""HTTP 도우미 — provider 는 HTTP 를 이 모듈로만 한다 (재시도 · 호출 간격을 더할 곳도 여기 하나).

    amake_json_request   요청 → JSON                        (비동기 — aextract_data 에서)
    amake_text_request   요청 → 글 (HTML 표 · CSV 다운로드)  (비동기)
    amake_bytes_request  요청 → 바이트 (zip 다운로드 — DART 고유번호 목록)  (비동기)
    make_json_request    요청 → JSON                        (동기 — extract_data 에서. 표준 라이브러리 urllib)
    make_text_request    요청 → 글                          (동기)
오류는 둘 다 같다: 401/403 UnauthorizedError · 429 RateLimitError · 그 밖의 4xx/5xx HttpStatusError.
본문은 json_body(JSON) 또는 form_body(application/x-www-form-urlencoded — OAuth 토큰 요청 등) 중 하나.

테스트는 이 함수를 가짜로 바꾸면 provider 경로가 네트워크 없이 돈다 (tests/conftest.py).
provider 는 `import MarketPulsePlatform.core.common.http as http` 후 `http.amake_json_request(...)` 로 부른다 —
`from ... import amake_json_request` 로 가져오면 테스트가 바꿔 끼울 수 없다.
"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any, Literal, Optional

import aiohttp

from MarketPulsePlatform.core.common.errors import RateLimitError, UnauthorizedError, UpstreamError


class HttpStatusError(UpstreamError):
    """데이터 소스가 4xx/5xx 를 돌려줬다."""


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    """서버 인증서 확인 — 시스템 저장소에 certifi 묶음을 더한다 (설치돼 있을 때). Windows 저장소에는 없는 루트가 있다 (treasurydirect.gov)."""
    context = ssl.create_default_context()
    try:
        import certifi
    except ImportError:
        return context
    context.load_verify_locations(cafile=certifi.where())
    return context


async def _request(
    url: str,
    *,
    as_: Literal["json", "text", "bytes"],
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    json_body: Optional[Any] = None,
    form_body: Optional[dict[str, Any]] = None,
    timeout: float = 30,
) -> Any:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        async with session.request(method, url, params=params, headers=headers, json=json_body, data=form_body, ssl=ssl_context()) as resp:
            if resp.status in (401, 403):
                raise UnauthorizedError(f"키가 거부됐습니다 ({resp.status}).")
            if resp.status == 429:
                raise RateLimitError("데이터 소스 호출 한도에 걸렸습니다 (429).")
            if resp.status >= 400:
                text = await resp.text()
                raise HttpStatusError(f"HTTP {resp.status}: {text[:200]}", upstream_status=resp.status)
            if as_ == "text":
                return await resp.text()
            if as_ == "bytes":
                return await resp.read()
            return await resp.json(content_type=None)


async def amake_json_request(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    json_body: Optional[Any] = None,
    form_body: Optional[dict[str, Any]] = None,
    timeout: float = 30,
) -> Any:
    """요청 한 번 → JSON. 401/403 UnauthorizedError · 429 RateLimitError · 그 밖의 오류 코드 HttpStatusError."""
    return await _request(url, as_="json", method=method, params=params, headers=headers, json_body=json_body,
                          form_body=form_body, timeout=timeout)


async def amake_text_request(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: float = 30,
) -> str:
    """요청 한 번 → 글. 오류 처리는 amake_json_request 와 같다."""
    return await _request(url, as_="text", method=method, params=params, headers=headers, timeout=timeout)


async def amake_bytes_request(
    url: str,
    *,
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: float = 60,
) -> bytes:
    """요청 한 번 → 바이트 (zip 등). 오류 처리는 amake_json_request 와 같다."""
    return await _request(url, as_="bytes", params=params, headers=headers, timeout=timeout)


# ── 동기 ───────────────────────────────────────────────
def _check(status: int, text: str) -> None:
    if status in (401, 403):
        raise UnauthorizedError(f"키가 거부됐습니다 ({status}).")
    if status == 429:
        raise RateLimitError("데이터 소스 호출 한도에 걸렸습니다 (429).")
    if status >= 400:
        raise HttpStatusError(f"HTTP {status}: {text[:200]}", upstream_status=status)


def _request_sync(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    json_body: Optional[Any] = None,
    form_body: Optional[dict[str, Any]] = None,
    timeout: float = 30,
) -> str:
    if params:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{urllib.parse.urlencode(params)}"
    data = None
    headers = dict(headers or {})
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers.setdefault("Content-Type", "application/json")
    elif form_body is not None:
        data = urllib.parse.urlencode(form_body).encode()
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        _check(exc.code, exc.read().decode("utf-8", errors="replace"))
        raise


def make_json_request(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    json_body: Optional[Any] = None,
    form_body: Optional[dict[str, Any]] = None,
    timeout: float = 30,
) -> Any:
    """요청 한 번 → JSON (동기). 오류 처리는 amake_json_request 와 같다."""
    return json.loads(_request_sync(url, method=method, params=params, headers=headers, json_body=json_body,
                                    form_body=form_body, timeout=timeout))


def make_text_request(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: float = 30,
) -> str:
    """요청 한 번 → 글 (동기)."""
    return _request_sync(url, method=method, params=params, headers=headers, timeout=timeout)
