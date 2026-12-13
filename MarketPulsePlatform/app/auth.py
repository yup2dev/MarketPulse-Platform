"""로그인 — 비밀번호 해시(bcrypt) · 토큰(JWT HS256).

    hash_password / verify_password   bcrypt ($2b$…) — users.hashed_password. bcrypt 는 72바이트까지만 쓰므로
                                      그 안으로 자른다
    issue(user_id, settings)          {access_token, refresh_token, fetcher_token, token_type}
                                      claims = {"sub": user_id, "exp", "iat", "type": access | refresh | fetcher}
    read_token(token, settings, type) 서명 · 만료 · type 확인 → claims. 틀리면 InvalidTokenError(401 invalid_token)

access 는 Authorization: Bearer 로, refresh 는 httpOnly 쿠키(경로 /api/auth)로만, fetcher 는 로컬 Fetcher 워커 등록에만 쓴다.
SECRET_KEY 가 없으면 프로세스마다 임의 키를 만든다 (개발용 — 재시작하면 모든 로그인이 풀린다).
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Optional

import bcrypt
import jwt

from MarketPulsePlatform.app.settings import Settings
from MarketPulsePlatform.core.common import MpError

log = logging.getLogger(__name__)

ALGORITHM = "HS256"
ACCESS, REFRESH, FETCHER, MCP = "access", "refresh", "fetcher", "mcp"
COOKIE_PATH = "/api/auth"
PASSWORD_MIN = 8          # 새 비밀번호 — 로그인은 길이를 보지 않는다
PASSWORD_MAX = 128


# ── 오류 ───────────────────────────────────────────────────
class AuthRequiredError(MpError):
    status_code = 401
    code = "auth_required"


class InvalidTokenError(MpError):
    """토큰이 틀렸거나 만료됐다 — 화면은 새로 고침을 시도하고, 그것도 안 되면 로그인으로 보낸다."""

    status_code = 401
    code = "invalid_token"


class InvalidCredentialsError(MpError):
    status_code = 401
    code = "invalid_credentials"


class InactiveUserError(MpError):
    status_code = 403
    code = "inactive_user"


class ForbiddenError(MpError):
    status_code = 403
    code = "forbidden"


class TooManyAttemptsError(MpError):
    status_code = 429
    code = "too_many_attempts"


class ConflictError(MpError):
    status_code = 409
    code = "conflict"


# ── 비밀번호 ───────────────────────────────────────────────
def _bytes(password: str) -> bytes:
    raw = password.encode("utf-8")
    while len(raw) > 72:                     # bcrypt 는 72바이트까지만 본다 — 글자 단위로 잘라 기존 해시와 맞춘다
        password = password[:-1]
        raw = password.encode("utf-8")
    return raw


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_bytes(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, hashed: Optional[str]) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(_bytes(password), hashed.encode("ascii"))
    except ValueError:
        return False


_DUMMY = hash_password(secrets.token_hex(8))


def check_login(password: str, hashed: Optional[str]) -> bool:
    """사용자가 없어도 bcrypt 를 한 번 돈다 — 응답 시간으로 가입 여부가 새지 않게."""
    ok = verify_password(password, hashed or _DUMMY)
    return ok and hashed is not None


# ── 토큰 ───────────────────────────────────────────────────
@lru_cache
def _fallback_secret() -> str:
    log.warning("SECRET_KEY 가 없습니다 — 임의 키로 서명합니다 (재시작하면 모든 로그인이 풀립니다). 운영에서는 꼭 설정하세요")
    return secrets.token_urlsafe(48)


def _secret(settings: Settings) -> str:
    return settings.jwt_secret or _fallback_secret()


def _token(user_id: str, kind: str, ttl: timedelta, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user_id, "iat": now, "exp": now + ttl, "type": kind}, _secret(settings), algorithm=ALGORITHM)


def issue(user_id: str, settings: Settings) -> dict[str, Any]:
    return {
        "access_token": _token(user_id, ACCESS, timedelta(minutes=settings.access_minutes), settings),
        "refresh_token": _token(user_id, REFRESH, timedelta(days=settings.refresh_days), settings),
        "fetcher_token": _token(user_id, FETCHER, timedelta(days=settings.fetcher_days), settings),
        "token_type": "bearer",
    }


def issue_mcp(user_id: str, settings: Settings) -> str:
    """MCP 연결 토큰 — 사용자의 Claude(Claude Code · Desktop)가 /api/mcp 에 붙일 Bearer. 읽기 도구만 연다."""
    return _token(user_id, MCP, timedelta(days=settings.mcp_token_days), settings)


def read_token(token: str, settings: Settings, kind: str = ACCESS) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, _secret(settings), algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})
    except jwt.ExpiredSignatureError:
        raise InvalidTokenError("로그인이 만료됐습니다. 다시 로그인하세요.") from None
    except jwt.InvalidTokenError:
        raise InvalidTokenError("토큰이 올바르지 않습니다.") from None
    if claims.get("type") != kind or not isinstance(claims.get("sub"), str):
        raise InvalidTokenError("토큰이 올바르지 않습니다.")
    return claims
