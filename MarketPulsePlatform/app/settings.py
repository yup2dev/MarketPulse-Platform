"""설정 — 환경 변수는 여기서만 읽는다. 나머지 코드는 Settings 를 받는다.

    REDIS_URL                    캐시 Redis (예: redis://localhost:6379/0). 없으면 캐시하지 않는다
    CACHE_PROVIDERS              캐시를 허용할 provider, 쉼표로 (예: fred,ecos). 약관상 결과를 사용자끼리 나눠도 되는 것만
    CACHE_PREFIX                 캐시 키 앞부분 — 버전을 올리면 이전 캐시를 한 번에 버린다 (기본 mp:v1)
    DATABASE_URL                 MarketPulse DB (예: sqlite:////opt/marketpulse/data/marketpulse.db). db provider 가 읽는다
    APP_DATABASE_URL             사용자 · 위젯 · 메뉴 테이블이 있는 DB — 비우면 DATABASE_URL (운영은 한 파일)
    SECRET_KEY                   토큰 서명 키 (HS256). 운영에서는 반드시
    ACCESS_TOKEN_EXPIRE_MINUTES  접근 토큰 수명 (기본 30)
    REFRESH_TOKEN_EXPIRE_DAYS    새로 고침 토큰(httpOnly 쿠키) 수명 (기본 7)
    FETCHER_TOKEN_EXPIRE_DAYS    로컬 Fetcher(exe) 워커 토큰 수명 (기본 30)
    AUTH_COOKIE_NAME             새로 고침 쿠키 이름 (기본 refresh_token)
    AUTH_COOKIE_SAMESITE         lax(기본) · none(프론트를 다른 도메인에 둘 때 — Secure 필요) · strict
    AUTH_COOKIE_SECURE           쿠키 Secure — https 운영에서는 true (기본 false)
    AUTH_COOKIE_DOMAIN           쿠키 도메인 (비우면 host-only)
    CORS_ORIGINS                 프론트 주소, 쉼표로. 비우면 CORS 를 켜지 않는다
    WIDGET_GATE                  위젯에 없는 데이터 호출 — off · log(기본, 기록만) · enforce(404 api_not_registered)
    WIDGET_GATE_LOCAL            target=local(사용자 PC exe) 호출의 게이트 — 기본 enforce
    ANTHROPIC_BASE_URL           화면 Copilot 패널이 부를 Claude 게이트웨이(프록시) 주소. 있으면 키 없이 켠다
    ANTHROPIC_AUTH_TOKEN         그 게이트웨이가 요구하는 토큰 (선택, Authorization: Bearer)
    ANTHROPIC_API_KEY            화면 Copilot 패널의 운영자 키 (선택). BASE_URL · KEY 둘 다 없으면 패널은 MCP 연결 안내를 보인다
    COPILOT_MODEL                Copilot 모델 (기본 claude-opus-5-5)
    COPILOT_HOURLY_LIMIT         사용자 한 명이 한 시간에 보낼 수 있는 Copilot 질문 수 (기본 30, 0 = 제한 없음)
    MCP_TOKEN_EXPIRE_DAYS        MCP(/api/mcp) 연결 토큰 수명 (기본 30)
    MCP_HOURLY_LIMIT             사용자 한 명이 한 시간에 부를 수 있는 MCP 도구 수 (기본 300, 0 = 제한 없음)
    ALERT_CHECK_MINUTES          가격 알림 전체 검사 주기(분, 기본 15, 0 = 끔 — 알림 목록을 열 때는 그 사용자 것을 본다)

관리자는 DB 의 users.role = 'admin' 이다 (환경 변수로 정하지 않는다).
provider 키(FRED_API_KEY 등)는 여기서 읽지 않는다 — core.common.credentials.EnvCredentialStore 가 요청마다 읽는다.
"""
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Optional

#: DB 를 지정하지 않았을 때 (개발) — 프로젝트 아래 var/ (git 에 넣지 않는다)
DEFAULT_APP_DB = "sqlite:///" + (Path(__file__).resolve().parents[2] / "var" / "app.db").as_posix()
GATE_MODES = ("off", "log", "enforce")
_TRUE = ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    redis_url: Optional[str] = None
    cache_providers: frozenset[str] = frozenset()
    cache_prefix: str = "mp:v1"
    database_url: Optional[str] = None
    app_database_url: str = DEFAULT_APP_DB
    jwt_secret: Optional[str] = None
    access_minutes: int = 30
    refresh_days: int = 7
    fetcher_days: int = 30
    cookie_name: str = "refresh_token"
    cookie_samesite: str = "lax"
    cookie_secure: bool = False
    cookie_domain: Optional[str] = None
    cors_origins: tuple[str, ...] = ()
    widget_gate: str = "log"
    widget_gate_local: str = "enforce"
    anthropic_api_key: Optional[str] = field(default=None, repr=False)
    anthropic_base_url: Optional[str] = None
    anthropic_auth_token: Optional[str] = field(default=None, repr=False)
    copilot_model: str = "claude-opus-5-5"
    copilot_hourly_limit: int = 30
    alert_check_minutes: int = 15
    batch_stale_hours: int = 30          # 운영 반영(sync)이 이만큼 없으면 관리자 알림 (0 = 끔)
    mcp_token_days: int = 30
    mcp_hourly_limit: int = 300
    telegram_bot_token: Optional[str] = field(default=None, repr=False)   # 운영자 봇 — 없으면 텔레그램 알림이 꺼진다

    def __post_init__(self) -> None:
        for name in ("widget_gate", "widget_gate_local"):
            if getattr(self, name) not in GATE_MODES:
                raise ValueError(f"{name.upper()}={getattr(self, name)!r} — {GATE_MODES} 중 하나")
        if self.cookie_samesite not in ("lax", "strict", "none"):
            raise ValueError(f"AUTH_COOKIE_SAMESITE={self.cookie_samesite!r} — lax · strict · none 중 하나")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("AUTH_COOKIE_SAMESITE=none 은 AUTH_COOKIE_SECURE=true 와 같이 써야 합니다 (브라우저가 쿠키를 버린다)")

    @property
    def copilot_mode(self) -> Optional[str]:
        """화면 Copilot 패널이 Claude 를 부르는 길 — proxy(게이트웨이) · api(운영자 키) · None(꺼짐, MCP 만)."""
        if self.anthropic_base_url:
            return "proxy"
        return "api" if self.anthropic_api_key else None

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        database_url = env.get("DATABASE_URL") or None
        return cls(
            redis_url=env.get("REDIS_URL") or None,
            cache_providers=frozenset(p.strip() for p in env.get("CACHE_PROVIDERS", "").split(",") if p.strip()),
            cache_prefix=env.get("CACHE_PREFIX") or "mp:v1",
            database_url=database_url,
            app_database_url=env.get("APP_DATABASE_URL") or database_url or DEFAULT_APP_DB,
            jwt_secret=env.get("SECRET_KEY"),
            access_minutes=int(env.get("ACCESS_TOKEN_EXPIRE_MINUTES") or 30),
            refresh_days=int(env.get("REFRESH_TOKEN_EXPIRE_DAYS") or 7),
            fetcher_days=int(env.get("FETCHER_TOKEN_EXPIRE_DAYS") or 30),
            cookie_name=env.get("AUTH_COOKIE_NAME") or "refresh_token",
            cookie_samesite=(env.get("AUTH_COOKIE_SAMESITE") or "lax").lower(),
            cookie_secure=(env.get("AUTH_COOKIE_SECURE") or "").lower() in _TRUE,
            cookie_domain=env.get("AUTH_COOKIE_DOMAIN") or None,
            cors_origins=tuple(o.strip().rstrip("/") for o in env.get("CORS_ORIGINS", "").split(",") if o.strip()),
            widget_gate=(env.get("WIDGET_GATE") or "log").lower(),
            widget_gate_local=(env.get("WIDGET_GATE_LOCAL") or "enforce").lower(),
            anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
            anthropic_base_url=(env.get("ANTHROPIC_BASE_URL") or "").rstrip("/") or None,
            anthropic_auth_token=env.get("ANTHROPIC_AUTH_TOKEN") or None,
            copilot_model=env.get("COPILOT_MODEL") or "claude-opus-5-5",
            copilot_hourly_limit=int(env.get("COPILOT_HOURLY_LIMIT") or 30),
            alert_check_minutes=max(0, int(env.get("ALERT_CHECK_MINUTES") or 15)),
            batch_stale_hours=max(0, int(env.get("BATCH_STALE_HOURS") or 30)),
            mcp_token_days=int(env.get("MCP_TOKEN_EXPIRE_DAYS") or 30),
            mcp_hourly_limit=int(env.get("MCP_HOURLY_LIMIT") or 300),
            telegram_bot_token=env.get("TELEGRAM_BOT_TOKEN") or None,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
