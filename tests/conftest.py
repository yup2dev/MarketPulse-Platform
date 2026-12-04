"""공용 픽스처 — 네트워크 없이 돈다 (FRED HTTP 를 가짜로 바꾼다)."""
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

import MarketPulsePlatform.core.common.http as http

FAKE_OBSERVATIONS = {
    "DGS10": [{"date": "2026-11-02", "value": "4.10"}, {"date": "2026-11-03", "value": "."}],
    "DGS2": [{"date": "2026-11-02", "value": "3.60"}, {"date": "2026-11-03", "value": "3.55"}],
}


@pytest.fixture(autouse=True)
def app_env(monkeypatch):
    """테스트마다 빈 메모리 앱 DB · 고정 JWT 키 · 게이트 기본값 — 캐시해 둔 설정 · DB · 게이트를 비운다."""
    from MarketPulsePlatform.app import deps

    from MarketPulsePlatform.app import login_guard

    monkeypatch.setenv("APP_DATABASE_URL", "sqlite://")
    monkeypatch.setenv("SECRET_KEY", "test-secret-test-secret-test-secret!")
    for name in ("WIDGET_GATE", "WIDGET_GATE_LOCAL", "DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)
    deps.reset()
    login_guard.clear_all()
    yield
    deps.reset()


REFERENCE = Path(__file__).parent / "fixtures" / "reference"


def load_reference(db) -> None:
    """기준 데이터 행(tests/fixtures/reference/NN_<표>.json)을 앱 DB 에 넣는다 — 운영 서버에 직접 적재해 둔 것과 같은 행.
    날짜 칸은 넣는 시각으로 채운다."""
    import json
    from datetime import datetime

    import sqlalchemy as sa

    from MarketPulsePlatform.app.db.orm import Base

    now = datetime.utcnow()
    for path in sorted(REFERENCE.glob("*.json")):
        table = Base.metadata.tables[path.stem.split("_", 1)[1]]
        stamps = [c.name for c in table.columns if isinstance(c.type, sa.DateTime)]
        rows = json.loads(path.read_text(encoding="utf-8"))
        db.execute(table.insert(), [{**{s: now for s in stamps}, **r} for r in rows])
    db.commit()


@pytest.fixture
def reference():
    """앱 DB 에 기준 데이터(공통 코드 · 메뉴 · provider 표시 정보 · 퀀트 카탈로그 · 기본 제공 전략 · 위젯)를 넣는다."""
    from MarketPulsePlatform.app import deps

    with deps.get_app_sessions()() as db:
        load_reference(db)


def register(client, email="a@example.com", password="password1", username=None):
    """가입 — 사용자 이름은 u_<이메일 앞부분>."""
    return client.post("/api/auth/register", json={"email": email, "password": password,
                                                   "username": username or "u_" + email.strip().split("@")[0].lower()})


def set_role(email: str, role: str) -> None:
    """users.role 을 바꾼다 (관리자는 DB 의 role 이다)."""
    from MarketPulsePlatform.app import deps
    from MarketPulsePlatform.app.db.orm import User

    with deps.get_app_sessions()() as db:
        db.query(User).filter(User.email == email).update({"role": role})
        db.commit()


@pytest.fixture
def login(client):
    """login(email, admin=False) — 가입 + 로그인 → Authorization 헤더."""
    def _login(email: str = "a@example.com", password: str = "password1", admin: bool = False) -> dict[str, str]:
        register(client, email, password)
        if admin:
            set_role(email, "admin")
        token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _login


@pytest.fixture
def fake_fred(monkeypatch):
    """FRED 요청을 가로채 FAKE_OBSERVATIONS · 계열 정보를 돌려준다. 받은 관측치 URL(쿼리 포함) 목록을 돌려준다."""
    seen: list[str] = []

    async def fake(url, *, params=None, **_):
        sid = (params or {}).get("series_id")
        if url.endswith("/fred/series"):   # 계열 정보
            return {"seriess": [{"title": f"{sid} title", "units": "Percent", "frequency": "Daily"}]}
        seen.append(f"{url}?{urlencode(params or {})}")
        return {"observations": FAKE_OBSERVATIONS.get(sid, [])}

    monkeypatch.setattr(http, "amake_json_request", fake)
    return seen


@pytest.fixture
def no_env_key(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)


@pytest.fixture
def client(fake_fred):
    from MarketPulsePlatform.app.main import app

    return TestClient(app)
