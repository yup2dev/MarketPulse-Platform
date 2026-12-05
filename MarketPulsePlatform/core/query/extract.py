"""Extractor — 받아 오기(2단계)를 fetcher.target 에 맞는 곳에서 돌린다.

    ServerExtractor  이 프로세스에서 fetcher.run_extract
    LocalExtractor   그 사용자 PC 의 Fetcher(exe)로 위임 — 통로(LocalBridge)는 app.realtime 이 꽂는다
    DbExtractor      DB 세션을 열어 fetcher.extract_data(db=세션, run_model=…) — 세션 공장은 app.db 가 꽂는다
                     run_model(provider, model, **params) → 행: 등록된 다른 모델을 이 요청의 키 · 사용자 · 캐시로 (DB 의 정의 표가
                     어느 모델을 부를지 정하는 조회 — 산업 데이터셋 같은 것)

통로 · 세션이 아직 꽂히지 않았으면 503 (fetcher_offline · db_unavailable). 다른 곳에서 대신 실행하지 않는다 —
local 로 선언한 조회는 서버에서 돌면 안 되는 조회이기 때문이다.
"""
import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, ContextManager, Optional, Protocol

from MarketPulsePlatform.core.abstract.fetcher import ExtractMode, Fetcher, Target
from MarketPulsePlatform.core.abstract.models import QueryParams
from MarketPulsePlatform.core.common.errors import FetcherOfflineError, ServiceUnavailableError


@dataclass(frozen=True)
class ExtractRequest:
    """받아 오기 한 번에 필요한 것."""

    provider: str
    model: str
    fetcher: type[Fetcher]
    query: QueryParams
    credentials: dict[str, str] = field(default_factory=dict)
    user_id: Optional[str] = None
    #: async 면 aextract_data 를, sync 면 extract_data 를 먼저 (server target 에서만 의미가 있다)
    mode: ExtractMode = "async"
    #: 다른 모델 조회 (provider, model, params) → 응답 — 실행기가 이 요청의 키(거르기 전) · 사용자로 채운다
    run: Optional[Callable[[str, str, dict[str, Any]], Awaitable[Any]]] = None


class Extractor(Protocol):
    async def extract(self, req: ExtractRequest) -> Any:
        """원본 데이터 — 3 · 4단계(계산 · 다듬기) 전의 값."""
        ...


class ServerExtractor:
    async def extract(self, req: ExtractRequest) -> Any:
        return await req.fetcher.run_extract(req.query, req.credentials, mode=req.mode)


class LocalBridge(Protocol):
    """사용자 PC 의 Fetcher 로 요청을 보내는 통로.

    query 는 표준 이름의 JSON 값이다 — exe 가 fetcher.make_query 로 다시 검증한다. 키는 보내지 않는다.
    실패는 FetcherOfflineError · FetcherTimeoutError · FetcherOutdatedError 또는 원격 오류(MpError)로 올린다.
    """

    async def call(self, user_id: str, provider: str, model: str, query: dict[str, Any]) -> Any: ...


class LocalExtractor:
    def __init__(self, bridge: Optional[LocalBridge] = None) -> None:
        self.bridge = bridge

    async def extract(self, req: ExtractRequest) -> Any:
        if self.bridge is None:
            raise FetcherOfflineError(req.provider, req.model, "로컬 Fetcher 연결이 아직 준비되지 않았습니다.")
        if not req.user_id:
            raise FetcherOfflineError(req.provider, req.model, "로그인한 사용자만 로컬 Fetcher 를 쓸 수 있습니다.")
        return await self.bridge.call(req.user_id, req.provider, req.model, req.query.model_dump(mode="json", exclude_none=True))


#: 부를 때마다 새 DB 세션을 여는 함수 — `with factory() as db:` (SQLAlchemy sessionmaker 그대로)
SessionFactory = Callable[[], ContextManager[Any]]


class DbExtractor:
    """세션을 열고 · 조회하고 · 닫는 것을 워커 스레드 하나에서 — 이벤트 루프를 막지 않고, 세션이 스레드를 넘나들지 않는다."""

    def __init__(self, session_factory: Optional[SessionFactory] = None) -> None:
        self.session_factory = session_factory

    async def extract(self, req: ExtractRequest) -> Any:
        factory = self.session_factory
        if factory is None:
            raise ServiceUnavailableError("DB 가 연결되지 않았습니다.", code="db_unavailable", provider=req.provider, model=req.model)

        loop = asyncio.get_running_loop()

        def run_model(provider: str, model: str, **params: Any) -> list[dict[str, Any]]:
            """워커 스레드에서 다른 모델을 부른다 — 이벤트 루프로 넘겨 끝날 때까지 기다린다."""
            if req.run is None:
                raise ServiceUnavailableError("다른 모델을 부를 실행기가 없습니다.", code="db_unavailable", provider=req.provider, model=req.model)
            res = asyncio.run_coroutine_threadsafe(req.run(provider, model, params), loop).result()
            return res.to_records()

        def work() -> Any:
            with factory() as db:
                return req.fetcher.extract_data(req.query, req.credentials, db=db, user_id=req.user_id, run_model=run_model)

        return await asyncio.to_thread(work)


def default_extractors() -> dict[Target, Extractor]:
    """통로 · 세션 없이 — 앱이 필요한 것만 바꿔 끼운다."""
    return {Target.SERVER: ServerExtractor(), Target.LOCAL: LocalExtractor(), Target.DB: DbExtractor()}
