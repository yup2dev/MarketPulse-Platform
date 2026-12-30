"""조립 — 레지스트리 · 캐시 · 실행기 · 키 저장소 · 요청 컨텍스트를 한 곳에서 만든다.

바꿔 끼우는 자리
  - 캐시: REDIS_URL 이 있으면 RedisCache, 없으면 NullCache
  - local 통로: app.realtime 의 FetcherPool(/ws/fetcher 로 들어온 사용자 PC 의 exe)을 LocalExtractor(bridge=...) 로.
    그 사용자의 exe 가 없으면 503 fetcher_offline
  - db 세션: DATABASE_URL 이 있으면 DbExtractor(session_factory=...), 없으면 503 db_unavailable
  - 사용자: get_user_id — Authorization: Bearer <JWT> (app/auth.py). 토큰이 없으면 익명(None), 틀리면 401 invalid_token
  - 앱 DB: get_db — 운영 DB 의 users · user_widgets · user_workspaces · menu_management … (app/db/orm, APP_DATABASE_URL)
  - 관리자: users.role == 'admin'. 관리자 전용 모델(Fetcher.admin_only — 서버 상태)은 경로 입구에서 확인한다 (admin_guard)
  - 위젯 게이트: get_gate → CommandContext.guard (경로 입구에서 (provider, model) 이 DB 위젯 행에 있는지 — services/widget_sources)

테스트는 reset() 으로 캐시해 둔 설정 · DB · 게이트를 비운다.
"""
import asyncio
from functools import lru_cache
from typing import Iterator, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from MarketPulsePlatform.app import auth
from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.services.widget_sources import WidgetGate
from MarketPulsePlatform.app.settings import Settings, get_settings
from MarketPulsePlatform.core.abstract import Target
from MarketPulsePlatform.core.common import (
    Cache, ChainedCredentialStore, EnvCredentialStore, MemoryCredentialStore, NullCache, RedisCache,
)
from MarketPulsePlatform.core.query import (
    CachePolicy, CommandContext, DbExtractor, Extractor, LocalExtractor, QueryExecutor, Registry,
)

@lru_cache
def get_registry() -> Registry:
    """providers/models/<이름>/ 폴더마다 provider 하나 — 폴더를 추가하면 저절로 붙는다. 닫아 둔 것(Provider.closed)은 싣지 않는다."""
    return Registry.from_package(include_closed=False)


def build_cache(settings: Settings) -> Cache:
    return RedisCache.from_url(settings.redis_url) if settings.redis_url else NullCache()


def build_extractors(settings: Settings) -> dict[Target, Extractor]:
    from MarketPulsePlatform.app.realtime import get_pool

    extractors: dict[Target, Extractor] = {Target.LOCAL: LocalExtractor(get_pool())}
    if settings.database_url:
        extractors[Target.DB] = DbExtractor(get_data_sessions())
    return extractors


@lru_cache
def get_data_sessions() -> Optional[sessionmaker]:
    """데이터 DB(배치 적재 표 — DATABASE_URL) 세션 함수. 없으면 None. 운영은 앱 DB 와 같은 파일."""
    url = get_settings().database_url
    if not url:
        return None
    from MarketPulsePlatform.app.db.session import make_session_factory

    return make_session_factory(url)


@lru_cache
def get_executor() -> QueryExecutor:
    settings = get_settings()
    return QueryExecutor(
        get_registry(),
        extractors=build_extractors(settings),
        cache=build_cache(settings),
        cache_policy=CachePolicy(providers=settings.cache_providers, prefix=settings.cache_prefix),
    )


#: 사용자 키 (개발용 메모리) → 없으면 운영자 키 (환경 변수)
user_keys = MemoryCredentialStore()
credential_store = ChainedCredentialStore(user_keys, EnvCredentialStore())


#: Authorization: Bearer — 없어도 통과(익명). /docs 에 Authorize 버튼이 생긴다
bearer = HTTPBearer(auto_error=False, description="POST /api/auth/login 이 준 access_token")


def get_user_id(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> Optional[str]:
    """토큰의 사용자 id — 토큰이 없으면 None(익명), 틀렸거나 만료면 401 invalid_token."""
    if credentials is None:
        return None
    return auth.read_token(credentials.credentials, get_settings(), auth.ACCESS)["sub"]


# ── 앱 DB ──────────────────────────────────────────────────
@lru_cache
def get_app_sessions() -> sessionmaker:
    from MarketPulsePlatform.app.db.session import make_app_session_factory

    return make_app_session_factory(get_settings().app_database_url)


def get_db() -> Iterator[Session]:
    with get_app_sessions()() as db:
        yield db


def get_data_db() -> Iterator[Optional[Session]]:
    """데이터 DB 세션 (시세 · 종목 마스터) — DATABASE_URL 이 없으면 None."""
    factory = get_data_sessions()
    if factory is None:
        yield None
        return
    with factory() as db:
        yield db


def get_current_user(user_id: Optional[str] = Depends(get_user_id), db: Session = Depends(get_db)) -> User:
    """로그인이 필요한 경로 — 토큰이 없으면 401 auth_required, 사용자가 지워졌으면 401 invalid_token, 비활성이면 403."""
    if user_id is None:
        raise auth.AuthRequiredError("로그인이 필요합니다.")
    user = db.get(User, user_id)
    if user is None:
        raise auth.InvalidTokenError("토큰의 사용자가 없습니다. 다시 로그인하세요.")
    if not user.is_active:
        raise auth.InactiveUserError("비활성 계정입니다.")
    return user


def is_admin(user: User) -> bool:
    return (user.role or "").lower() == "admin"


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not is_admin(user):
        raise auth.ForbiddenError("관리자만 할 수 있습니다.")
    return user


# ── 위젯 게이트 ─────────────────────────────────────────────
@lru_cache
def get_gate() -> WidgetGate:
    settings = get_settings()
    return WidgetGate(get_app_sessions(), get_registry, mode=settings.widget_gate, local_mode=settings.widget_gate_local)


def check_admin(user_id: Optional[str]) -> None:
    """관리자인가 — 아니면 401 (로그인 안 함 · 사용자 없음) 또는 403."""
    if user_id is None:
        raise auth.AuthRequiredError("로그인이 필요합니다.")
    with get_app_sessions()() as db:
        user = db.get(User, user_id)
        if user is None:
            raise auth.InvalidTokenError("토큰의 사용자가 없습니다. 다시 로그인하세요.")
        if not user.is_active or not is_admin(user):
            raise auth.ForbiddenError("관리자만 볼 수 있습니다.")


def admin_guard(user_id: Optional[str], inner):
    """위젯 게이트 앞에 — admin_only 모델이면 관리자인지 먼저 본다 (/api/data 입구가 ctx.check 를 부른다)."""
    async def guard(provider: str, model: str, target: Target) -> None:
        fetcher = get_registry().get(provider).fetcher_dict.get(model)   # 가공용 Data 는 관리자 전용이 없다
        if fetcher is not None and fetcher.admin_only:
            await asyncio.to_thread(check_admin, user_id)
        await inner(provider, model, target)

    return guard


def get_context(user_id: Optional[str] = Depends(get_user_id)) -> CommandContext:
    registry = get_registry()
    return CommandContext(
        executor=get_executor(),
        credentials=credential_store.get(registry.all_credential_keys(), user_id),
        user_id=user_id,
        guard=admin_guard(user_id, get_gate().guard_for(user_id)),
    )


def reset() -> None:
    """캐시해 둔 설정 · 레지스트리 · 실행기 · 앱 DB · 게이트를 비운다 (테스트 · 설정 바꾼 뒤)."""
    for cached in (get_settings, get_registry, get_executor, get_app_sessions, get_data_sessions, get_gate):
        cached.cache_clear()
    from MarketPulsePlatform.app.realtime import reset_pool

    reset_pool()
