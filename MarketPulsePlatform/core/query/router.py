"""라우터 파일 자동 등록 — 패키지 아래 모듈의 APIRouter 를 앱에 붙인다 (등록 목록을 손으로 쓰지 않는다).

데이터 조회 경로는 여기서 만들지 않는다 — 등록된 fetcher · 가공용 Data 마다 /api/data/{provider}/{모델} 이
저절로 생긴다 (app/api/data.py). 이 파일은 그 밖의 API(로그인 · 메뉴 · 위젯 설정 …) 파일을 붙이기만 한다.
"""
import importlib
import pkgutil
from typing import Any, Sequence, Union

from fastapi import APIRouter, FastAPI


def include_routers(app: Union[FastAPI, APIRouter], *packages: str) -> list[str]:
    """패키지 아래 모든 모듈을 import 해 모듈 수준의 APIRouter 를 자기 prefix 그대로 app 에 붙인다.

    - 다른 모듈에서 가져온(import 한) 라우터는 한 번만 붙인다.
    - 같은 경로 · 메서드가 두 번 생기면 실패한다 — 조용히 덮어쓰지 않는다.
    붙인 모듈 이름 목록을 돌려준다 (모듈 이름 순).
    """
    seen: set[int] = set()
    included: list[str] = []
    for module in _walk_modules(packages):
        found = False
        for obj in vars(module).values():
            if id(obj) in seen:
                continue
            if not isinstance(obj, APIRouter):
                continue
            app.include_router(obj)
            seen.add(id(obj))
            found = True
        if found:
            included.append(module.__name__)
    _check_duplicates(app)
    return included


def _flat_routes(app: Union[FastAPI, APIRouter]) -> list[Any]:
    """붙인 라우터 안의 경로까지 펼친 목록 — FastAPI 0.16x 부터 app.routes 에는 붙인 라우터가 덩어리(_IncludedRouter)로 남는다."""
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:          # 예전 FastAPI — app.routes 가 이미 펼쳐져 있다
        return list(app.routes)
    return list(iter_route_contexts(app.routes))


def _check_duplicates(app: Union[FastAPI, APIRouter]) -> None:
    taken: dict[tuple[str, str], str] = {}
    for r in _flat_routes(app):
        for method in getattr(r, "methods", None) or ():
            key = (getattr(r, "path", ""), method)
            if key in taken:
                raise RuntimeError(f"경로 충돌: {method} {key[0]} — {taken[key]} 와 {getattr(r, 'name', '?')}")
            taken[key] = getattr(r, "name", "?")


def _walk_modules(packages: Sequence[str]) -> list[Any]:
    """패키지와 하위 모듈 전부 (이름 순). import 오류는 그대로 올린다 — 조용히 빠지면 경로가 사라진다."""
    modules = []
    for name in packages:
        pkg = importlib.import_module(name)
        modules.append(pkg)
        for info in pkgutil.walk_packages(getattr(pkg, "__path__", []), prefix=f"{name}."):
            modules.append(importlib.import_module(info.name))
    return sorted(modules, key=lambda m: m.__name__)
