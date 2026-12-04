"""가입 · 로그인 · 새로 고침 · 로그아웃 · 내 정보. /api/auth/* (users 테이블).

  POST /api/auth/register      {email, username, password, full_name?} → 201 {access_token, fetcher_token, token_type, user}
                               + 새로 고침 쿠키 (400 이미 있는 이메일 · 사용자 이름)
  POST /api/auth/login         {email, password} → {access_token, fetcher_token, token_type, user} + 새로 고침 쿠키
                               같은 (IP, 이메일)에서 15분에 5번 틀리면 429 (login_guard)
  POST /api/auth/refresh       새로 고침 쿠키 → 위와 같다. 새 새로 고침 토큰은 쿠키로만
  POST /api/auth/logout        → {message} — 쿠키를 지운다 (접근 토큰은 화면이 메모리에서 버린다)
  GET  /api/auth/me            → user.to_dict()
  GET  /api/auth/verify-token  → {valid: true, user}

user 는 users 행의 to_dict() — {user_id, email, username, full_name, is_active, is_verified, role, created_at, last_login}.
관리자는 role == 'admin'. 새로 고침 토큰은 httpOnly 쿠키(경로 /api/auth, 이름 AUTH_COOKIE_NAME)라 화면 스크립트가 읽을 수 없다.
fetcher_token 은 로컬 Fetcher(exe) 워커 등록용이라 화면이 읽어 exe 에 넘긴다.
"""
import re
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from MarketPulsePlatform.app import auth, login_guard
from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.app.settings import Settings, get_settings
from MarketPulsePlatform.core import MpError

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AccountTakenError(MpError):
    status_code = 400
    code = "account_taken"


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str) -> str:
    v = v.strip().lower()
    if not _EMAIL.match(v):
        raise ValueError("이메일 형식이 아닙니다")
    return v


class UserRegister(BaseModel):
    email: str = Field(max_length=255)
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=auth.PASSWORD_MIN, max_length=auth.PASSWORD_MAX)
    full_name: Optional[str] = Field(default=None, max_length=200)

    _check_email = field_validator("email")(_email)


class UserLogin(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=auth.PASSWORD_MAX)

    _check_email = field_validator("email")(_email)




def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.cookie_name, value=token, httponly=True, secure=settings.cookie_secure,
        samesite=settings.cookie_samesite, domain=settings.cookie_domain, path=auth.COOKIE_PATH,
        max_age=settings.refresh_days * 24 * 3600,
    )


def _issue(response: Response, user: User, db: Session) -> dict[str, Any]:
    """토큰 발급 — 새로 고침 토큰은 쿠키로, 나머지는 본문으로. 마지막 로그인 시각을 적는다."""
    settings = get_settings()
    tokens = auth.issue(user.user_id, settings)
    _set_cookie(response, tokens["refresh_token"], settings)
    user.last_login = datetime.utcnow()
    db.commit()
    return {
        "access_token": tokens["access_token"],
        "fetcher_token": tokens["fetcher_token"],
        "token_type": tokens["token_type"],
        "user": user.to_dict(),
    }


@router.post("/register", status_code=201)
def register(body: UserRegister, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email = body.email
    if db.query(User).filter(User.email == email).first():
        raise AccountTakenError("Email already registered")
    if db.query(User).filter(User.username == body.username).first():
        raise AccountTakenError("Username already taken")
    user = User(
        user_id=f"user_{uuid.uuid4().hex[:16]}", email=email, username=body.username,
        hashed_password=auth.hash_password(body.password), full_name=body.full_name,
        is_active=True, is_verified=False, role="user",
    )
    db.add(user)
    db.commit()
    return _issue(response, user, db)


@router.post("/login")
def login(body: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email = body.email
    key = login_guard.key_for(request.client.host if request.client else None, email)
    wait = login_guard.retry_after(key)
    if wait:
        raise auth.TooManyAttemptsError(f"로그인 시도가 너무 많습니다. {(wait + 59) // 60}분 뒤에 다시 시도하세요.",
                                        retry_after=wait)
    user = db.query(User).filter(User.email == email).first()
    if not auth.check_login(body.password, user.hashed_password if user else None):
        login_guard.record_failure(key)
        raise auth.InvalidCredentialsError("Incorrect email or password")
    if not user.is_active:  # type: ignore[union-attr]
        raise auth.InactiveUserError("User account is inactive")
    login_guard.reset(key)
    return _issue(response, user, db)  # type: ignore[arg-type]


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise auth.InvalidTokenError("refresh token이 없습니다")
    claims = auth.read_token(token, settings, auth.REFRESH)
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise auth.InvalidTokenError("사용자를 찾을 수 없거나 비활성 계정")
    return _issue(response, user, db)


@router.post("/logout")
def logout(response: Response, _: User = Depends(get_current_user)) -> dict[str, str]:
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, domain=settings.cookie_domain, path=auth.COOKIE_PATH)
    return {"message": "Successfully logged out"}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return user.to_dict()


@router.get("/verify-token")
def verify_token(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"valid": True, "user": user.to_dict()}
