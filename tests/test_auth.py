"""로그인 — users 테이블 (bcrypt · JWT HS256 · 새로 고침 쿠키 · role=admin)."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from conftest import register, set_role

from MarketPulsePlatform.app import auth, deps
from MarketPulsePlatform.app.settings import Settings

SECRET = "test-secret-test-secret-test-secret!"
COOKIE = "refresh_token"


def code(r):
    return r.json()["detail"]["code"]


def login(client, email="a@example.com", password="password1"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_register_issues_tokens_and_user(client):
    r = register(client, email="  A@Example.com ", username="alice")
    body = r.json()
    assert r.status_code == 201 and body["token_type"] == "bearer" and body["access_token"] and body["fetcher_token"]
    user = body["user"]
    assert user["email"] == "a@example.com" and user["username"] == "alice" and user["role"] == "user"
    assert user["user_id"].startswith("user_") and "hashed_password" not in user
    assert "HttpOnly" in r.headers["set-cookie"] and "refresh_token" not in body


def test_login_and_me(client):
    register(client)
    body = login(client).json()
    assert body["user"]["email"] == "a@example.com" and body["user"]["last_login"]
    h = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/auth/me", headers=h).json()["email"] == "a@example.com"
    v = client.get("/api/auth/verify-token", headers=h).json()
    assert v["valid"] is True and v["user"]["email"] == "a@example.com"


def test_register_rejects_duplicates_and_bad_input(client):
    register(client)
    assert code(register(client, email="A@example.com", username="other")) == "account_taken"
    assert code(register(client, email="b@example.com", username="u_a")) == "account_taken"
    assert register(client, email="c@example.com", password="short").status_code == 422
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, email="d@example.com", username="ab").status_code == 422


@pytest.mark.parametrize("email,password", [("a@example.com", "wrong-pass"), ("nobody@example.com", "password1")])
def test_login_failure_does_not_say_which_part(client, email, password):
    register(client)
    r = login(client, email, password)
    assert r.status_code == 401 and code(r) == "invalid_credentials"


def test_login_is_throttled_after_five_failures(client):
    register(client)
    for _ in range(5):
        assert login(client, password="wrong-pass").status_code == 401
    r = login(client)                                                      # 맞는 비밀번호여도 잠시 막힌다
    assert r.status_code == 429 and code(r) == "too_many_attempts" and r.json()["detail"]["retry_after"] > 0


def test_inactive_user_cannot_log_in(client):
    from MarketPulsePlatform.app.db.orm import User

    token = register(client).json()["access_token"]
    with deps.get_app_sessions()() as db:
        db.query(User).update({"is_active": False})
        db.commit()
    assert code(login(client)) == "inactive_user"
    assert code(client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})) == "inactive_user"


def test_me_needs_a_valid_token(client):
    assert code(client.get("/api/auth/me")) == "auth_required"
    assert code(client.get("/api/auth/me", headers={"Authorization": "Bearer nope"})) == "invalid_token"


def _token(**overrides):
    now = datetime.now(timezone.utc)
    claims = {"sub": "u1", "iat": now, "exp": now + timedelta(minutes=5), "type": "access", **overrides}
    return jwt.encode(claims, SECRET, algorithm="HS256")


@pytest.mark.parametrize("token", [
    _token(exp=datetime.now(timezone.utc) - timedelta(seconds=1)),          # 만료
    jwt.encode({"sub": "u1", "iat": 1, "exp": 4102444800, "type": "access"}, "other-secret-other-secret-other!", algorithm="HS256"),
    _token(type="refresh"),                                                  # 접근 토큰이 아니다
    _token(type="fetcher"),
    jwt.encode({"sub": "u1", "type": "access"}, SECRET, algorithm="HS256"),  # exp 없음
])
def test_bad_tokens_are_401(client, token):
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and code(r) == "invalid_token"


def test_none_algorithm_is_refused():
    unsigned = jwt.encode({"sub": "u1", "iat": 1, "exp": 4102444800, "type": "access"}, None, algorithm="none")
    with pytest.raises(auth.InvalidTokenError):
        auth.read_token(unsigned, Settings(jwt_secret=SECRET))


def test_token_of_deleted_user_is_401(client):
    token = auth.issue("ghost", deps.get_settings())["access_token"]
    assert code(client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})) == "invalid_token"


def test_password_hash_is_bcrypt_like_the_old_backend():
    h = auth.hash_password("password1")
    assert h.startswith("$2b$") and "password1" not in h
    assert auth.verify_password("password1", h) and not auth.verify_password("password2", h)
    assert not auth.verify_password("password1", "garbage")
    long = "가" * 40                                                        # 120바이트 — bcrypt 는 72바이트까지만 본다
    assert auth.verify_password(long, auth.hash_password(long))


def test_admin_is_the_role_column(client, login):
    admin, user = login("boss@example.com", admin=True), login("x@example.com")
    assert client.get("/api/auth/me", headers=admin).json()["role"] == "admin"
    assert client.get("/api/auth/me", headers=user).json()["role"] == "user"
    assert client.post("/api/admin/data-catalog/sync", headers=user).status_code == 403
    assert client.post("/api/admin/data-catalog/sync", headers=admin).status_code == 200


# ── 새로 고침 · 로그아웃 (httpOnly 쿠키) ────────────────────────
def test_login_sets_httponly_refresh_cookie(client):
    register(client)
    r = login(client)
    cookie = r.headers["set-cookie"]
    assert f"{COOKIE}=" in cookie and "HttpOnly" in cookie and "Path=/api/auth" in cookie
    assert "refresh_token" not in r.json()                                 # 본문에는 없다


def test_refresh_gives_a_new_access_token(client):
    register(client)
    login(client)
    r = client.post("/api/auth/refresh")                                   # TestClient 가 쿠키를 들고 있다
    assert r.status_code == 200 and r.json()["user"]["email"] == "a@example.com"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200


def test_refresh_without_cookie_is_401(client):
    assert code(client.post("/api/auth/refresh")) == "invalid_token"


def test_access_token_is_not_a_refresh_token(client):
    register(client)
    access = login(client).json()["access_token"]
    client.cookies.clear()                       # 로그인이 준 refresh 쿠키를 지우고 access 토큰만 (httpx2 는 같은 이름 쿠키를 둘 다 보낸다)
    client.cookies.set(COOKIE, access, path="/api/auth")
    assert code(client.post("/api/auth/refresh")) == "invalid_token"


def test_logout_clears_the_cookie(client):
    register(client)
    access = login(client).json()["access_token"]
    r = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {access}"})
    assert r.status_code == 200 and f'{COOKIE}=""' in r.headers["set-cookie"]


def test_samesite_none_needs_secure():
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(cookie_samesite="none", cookie_secure=False)


def test_cors_allows_configured_origin_with_credentials(monkeypatch):
    from fastapi.testclient import TestClient
    from MarketPulsePlatform.app.main import create_app

    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    deps.get_settings.cache_clear()
    c = TestClient(create_app())
    ok = c.options("/api/auth/login", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert ok.headers["access-control-allow-credentials"] == "true"
    bad = c.options("/api/auth/login", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers
