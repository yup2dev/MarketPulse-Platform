"""앱 진입점 — uvicorn MarketPulsePlatform.app.main:app --reload

데이터 경로는 등록된 모델마다 저절로 생긴다 — /api/data/{provider}/{등록 이름} (app/api/data.py).
그 밖의 API 는 include_routers 가 ROUTER_PACKAGES 아래 파일의 모듈 수준 `router` 를 붙인다. 경로가 겹치면 시작이 실패한다.

오류 응답은 하나의 꼴: {"detail": {"code": ..., "message": ..., ...}} — FastAPI 의 파라미터 검증 오류도 같은 꼴로 바꾼다.

기동할 때 데이터 카탈로그(data_model_* 표)를 Fetcher 등록 정보와 맞춘다 — 위젯 만들기 화면 · 깨진 위젯 점검이 읽는다.
운영 모니터링 — 요청 계측 미들웨어(app/middleware.py)와 15초 표본 작업(core.common.monitor.sampler_loop).
"""
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from MarketPulsePlatform.app.middleware import RequestMetricsMiddleware, capture_route
from MarketPulsePlatform.app.settings import get_settings
from MarketPulsePlatform.core.common import InvalidParamsError, MpError
from MarketPulsePlatform.core.query import include_routers

#: 라우터를 찾을 패키지
ROUTER_PACKAGES = ("MarketPulsePlatform.app.api",)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    import asyncio

    from MarketPulsePlatform.app.deps import get_app_sessions, get_data_sessions, get_registry
    from MarketPulsePlatform.app.services.alerts import alert_loop
    from MarketPulsePlatform.app.services.data_catalog import sync_on_startup
    from MarketPulsePlatform.app.services.telegram import poll_loop

    from MarketPulsePlatform.core.common.monitor import sampler_loop

    await asyncio.to_thread(sync_on_startup, get_app_sessions(), get_registry())
    tasks = [asyncio.create_task(sampler_loop()), asyncio.create_task(alert_loop(get_app_sessions(), get_data_sessions(), get_settings().alert_check_minutes,
                                                                                get_settings().batch_stale_hours)),
             asyncio.create_task(poll_loop(get_app_sessions()))]   # 토큰이 없으면 바로 끝난다
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()


def _error(exc: MpError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.to_body()})


def create_app() -> FastAPI:
    app = FastAPI(title="MarketPulsePlatform", version="1.0.0", lifespan=lifespan,
                  dependencies=[Depends(capture_route)])   # 계측이 경로 템플릿으로 묶게
    app.add_middleware(RequestMetricsMiddleware)
    origins = get_settings().cors_origins
    if origins:   # 프론트를 다른 주소에 둘 때 — 새로 고침 쿠키가 실리도록 credentials 허용 (그래서 '*' 는 쓰지 않는다)
        app.add_middleware(CORSMiddleware, allow_origins=list(origins), allow_credentials=True,
                           allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(MpError)
    async def _mp_error(request: Request, exc: MpError) -> JSONResponse:
        return _error(exc)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(InvalidParamsError("파라미터 오류", errors=jsonable_encoder(exc.errors())))

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """살아 있는지만 (컨테이너 healthcheck)."""
        return {"status": "ok"}

    @app.get("/health/ready", tags=["system"])
    async def health_ready() -> JSONResponse:
        """요청을 받을 수 있는지 — 앱 DB 가 읽히면 200, 아니면 503 (배포 확인 · 외부 감시).
        캐시는 결과에 적기만 한다: Redis 가 죽어도 조회는 원본으로 계속되기 때문 (core.common.cache)."""
        import asyncio

        from sqlalchemy import text

        from MarketPulsePlatform.app.deps import get_app_sessions, get_executor

        def db_ok() -> bool:
            try:
                with get_app_sessions()() as db:
                    db.execute(text("SELECT 1"))
                return True
            except Exception:
                return False

        db = await asyncio.to_thread(db_ok)
        cache = await get_executor().cache.ping()
        body = {"status": "ok" if db else "fail", "db": db, "cache": cache}
        return JSONResponse(status_code=200 if db else 503, content=body)

    include_routers(app, *ROUTER_PACKAGES)
    return app


app = create_app()
