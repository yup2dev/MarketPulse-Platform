"""경로 자동 등록 — 라우터 파일은 패키지에 두면 붙고, 데이터 경로는 등록된 모델마다 생긴다."""
import sys
import textwrap

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from MarketPulsePlatform.core import include_routers

FILES = {
    "__init__.py": "",
    "rates.py": """
        from fastapi import APIRouter
        router = APIRouter(prefix="/api/rates", tags=["rates"])
        @router.get("/ping")
        def ping(n: int = 1):
            return {"n": n}
    """,
    # 하위 패키지도 훑는다
    "sub/__init__.py": "",
    "sub/fx.py": """
        from fastapi import APIRouter
        router = APIRouter(prefix="/api/currency", tags=["fx"])
        @router.get("/latest")
        def latest():
            return {"ok": True}
    """,
    # 다른 모듈 라우터를 가져오기만 한 모듈 — 두 번 붙이지 않는다
    "zz_reexport.py": "from autoroutes.rates import router",
}


@pytest.fixture
def autoroutes(tmp_path, monkeypatch):
    for rel, body in FILES.items():
        f = tmp_path / "autoroutes" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(textwrap.dedent(body), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "autoroutes"
    for name in [m for m in sys.modules if m == "autoroutes" or m.startswith("autoroutes.")]:
        del sys.modules[name]


def test_routers_are_found_without_registration(autoroutes):
    app = FastAPI()
    included = include_routers(app, autoroutes)
    assert included == ["autoroutes.rates", "autoroutes.sub.fx"]      # zz_reexport 는 가져오기만 했다 — 두 번 붙지 않는다

    client = TestClient(app)
    assert client.get("/api/rates/ping", params={"n": 3}).json() == {"n": 3}
    assert client.get("/api/currency/latest").json() == {"ok": True}


def test_every_registered_model_gets_a_route_by_its_name():
    """fetcher_dict 에 등록한 이름 그대로 /api/data/{provider}/{모델} — 손으로 선언하는 경로는 없다. 닫은 provider 는 하나도 없다."""
    from MarketPulsePlatform.app.main import app
    from MarketPulsePlatform.core import Registry

    served = {f"/api/data/{p}/{m}" for p, m, _ in Registry.from_package(include_closed=False).models()}
    closed = {f"/api/data/{p}/{m}" for p, m, _ in Registry.from_package().models()} - served
    paths = set(app.openapi()["paths"])
    assert served <= paths and closed and not closed & paths
    assert {"/api/data/fred/FredSeries", "/api/data/ecos/EcosSeries", "/api/data/yahoo/PricePerformance"} <= paths
    assert not any(p.startswith(("/api/macro", "/api/stock", "/api/quant/", "/api/system")) for p in paths)


def test_same_path_in_two_modules_fails_at_startup(tmp_path, monkeypatch):
    """다른 모듈의 라우터끼리 같은 경로 · 메서드를 만들면 시작이 실패한다 (붙인 라우터 안까지 본다)."""
    pkg = tmp_path / "clash"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    for name in ("one", "two"):
        (pkg / f"{name}.py").write_text(textwrap.dedent("""
            from fastapi import APIRouter
            router = APIRouter(prefix="/api/same")
            @router.get("/x")
            def x():
                return {}
        """), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        with pytest.raises(RuntimeError, match="경로 충돌: GET /api/same/x"):
            include_routers(FastAPI(), "clash")
    finally:
        for name in [m for m in sys.modules if m == "clash" or m.startswith("clash.")]:
            del sys.modules[name]
