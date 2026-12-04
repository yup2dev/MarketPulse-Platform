"""core — 플랫폼 공통 기반. 세 층이고 아래 층은 위 층을 모른다 (common ← abstract ← query).

    common    오류 · 경고 · HTTP · 키 저장소 · 캐시 · MpResponse
    abstract  provider 가 상속하는 베이스 — QueryParams · Data · Fetcher · Target · Provider
    query     실행 — Registry · QueryExecutor · Extractor · CachePolicy · 라우터 파일 자동 등록

어디서든 한 곳에서 가져다 쓴다:

    from MarketPulsePlatform.core import ApiFetcher, Data, Provider, QueryParams, add_warning

이름은 처음 쓸 때 그 층만 import 한다 (지연 로딩). provider · worker(exe) 가 core 를 써도
core.query(FastAPI)까지 끌려오지 않게 하려는 것이다 — tests/test_architecture.py 가 지킨다.
"""
from importlib import import_module
from typing import TYPE_CHECKING, Any

_LAYERS: dict[str, tuple[str, ...]] = {
    "common": (
        "Cache", "MemoryCache", "NullCache", "RedisCache",
        "ChainedCredentialStore", "CredentialStore", "EnvCredentialStore", "MemoryCredentialStore",
        "require_key", "require_keys",
        "EmptyDataError", "FetcherOfflineError", "FetcherOutdatedError", "FetcherTimeoutError", "InvalidParamsError",
        "MissingCredentialError", "MpError", "MpWarning", "NotFoundError", "ProcessingError", "RateLimitError",
        "ServiceUnavailableError", "UnauthorizedError", "UpstreamError",
        "HttpStatusError", "amake_json_request", "amake_text_request", "make_json_request", "make_text_request", "run_sync",
        "MpResponse", "add_warning", "collect_warnings",
    ),
    "abstract": (
        "ApiFetcher", "ComputeFetcher", "Data", "DbFetcher", "ExtractMode", "Fetcher", "LibraryFetcher", "LocalFetcher", "MetaResult",
        "ProcessData", "Provider", "QueryParams", "Target",
    ),
    "query": (
        "CachePolicy", "CommandContext", "Guard", "QueryExecutor",
        "DbExtractor", "Extractor", "ExtractRequest", "LocalBridge", "LocalExtractor", "ServerExtractor",
        "Registry", "include_routers",
    ),
}
_WHERE = {name: layer for layer, names in _LAYERS.items() for name in names}

__all__ = sorted(_WHERE)


def __getattr__(name: str) -> Any:
    layer = _WHERE.get(name)
    if layer is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f"{__name__}.{layer}"), name)
    globals()[name] = value  # 다음부터는 바로 찾는다
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


if TYPE_CHECKING:  # IDE · 타입 검사기용 — 실행 시에는 import 하지 않는다
    from MarketPulsePlatform.core.abstract import *  # noqa: F401,F403
    from MarketPulsePlatform.core.common import *  # noqa: F401,F403
    from MarketPulsePlatform.core.query import *  # noqa: F401,F403
