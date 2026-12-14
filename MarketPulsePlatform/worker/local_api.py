"""127.0.0.1:8765 — 화면(web/src/common/api/localFetcher.js)이 부르는 창구.

  GET    /health       살아 있는가 (아무 출처나 — 화면이 '실행 중' 표시에 쓴다)
  GET    /link         {linked, connected, logged_in, backend}
  POST   /link         {linked} — 끄면 서버 연결을 닫고 요청을 받지 않는다 (프로세스는 계속)
  POST   /user-token   {token, backend} — 로그인한 화면이 fetcher 토큰을 넘긴다
  DELETE /user-token   {token} — 로그아웃. 저장된 토큰이 그 토큰일 때만 지운다
  GET    /keys         이 PC 에 저장한 데이터 소스 키 — 있는지와 가린 값만 ({kis: {appkey: "PSab…", account: "1234****-01", …}})
  PUT    /keys         {provider, values: {칸: 값}} — 빈 값은 지운다. 키는 이 PC 에만 (서버로 보내지 않는다)
  DELETE /keys         {provider} — 그 provider 의 키를 전부 지운다
  POST   /shutdown     종료 (X-MarketPulse-Control 헤더 — 미리 묻기(preflight)를 거치게)

/health 밖은 허용한 출처(ALLOWED_ORIGINS + MP_FETCHER_ORIGINS)의 화면만 부를 수 있다 —
다른 사이트가 이 PC 의 Fetcher 를 자기 서버에 붙이거나 끄지 못하게.
"""
import asyncio
import os
from typing import Awaitable, Callable, Optional
from urllib.parse import urlsplit

from aiohttp import web

from MarketPulsePlatform.worker import __version__
from MarketPulsePlatform.worker.keys import FIELDS
from MarketPulsePlatform.worker.link import Link

HOST, PORT = "127.0.0.1", 8765
ALLOWED_ORIGINS = frozenset({
    "https://finance.dns-co.kr",
    "http://localhost:5173", "http://127.0.0.1:5173",
})
CONTROL_HEADER = "X-MarketPulse-Control"


def allowed_origins() -> frozenset[str]:
    extra = {o.strip().rstrip("/") for o in os.environ.get("MP_FETCHER_ORIGINS", "").split(",") if o.strip()}
    return ALLOWED_ORIGINS | extra


def _cors(request: web.Request, response: web.StreamResponse, origins: frozenset[str], public: bool = False) -> None:
    origin = request.headers.get("Origin")
    if public:
        response.headers["Access-Control-Allow-Origin"] = "*"
    elif origin in origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"


def _http_backend(value: object, origin: Optional[str]) -> Optional[str]:
    """화면이 준 백엔드 주소 — 비었으면(같은 출처 배포 · 개발 프록시) 화면의 출처."""
    url = (value if isinstance(value, str) and value else origin) or ""
    parts = urlsplit(url)
    return url.rstrip("/") if parts.scheme in ("http", "https") and parts.netloc else None


def make_app(link: Link, stop: Callable[[], Awaitable[None]] | Callable[[], None]) -> web.Application:
    origins = allowed_origins()

    @web.middleware
    async def guard(request: web.Request, handler):
        public = request.path == "/health"
        if request.method == "OPTIONS":   # 미리 묻기 — 허용한 출처에만 답한다
            response = web.Response(status=204)
            if request.headers.get("Origin") in origins or public:
                _cors(request, response, origins, public)
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = f"Content-Type, {CONTROL_HEADER}"
                response.headers["Access-Control-Allow-Private-Network"] = "true"
                response.headers["Access-Control-Max-Age"] = "600"
            return response
        if not public and request.headers.get("Origin") not in origins:
            return web.json_response({"detail": "허용하지 않은 출처입니다."}, status=403)
        response = await handler(request)
        _cors(request, response, origins, public)
        return response

    async def health(request: web.Request) -> web.Response:
        return web.json_response({"status": "ok", "version": __version__})

    async def get_link(request: web.Request) -> web.Response:
        return web.json_response(link.status())

    async def set_link(request: web.Request) -> web.Response:
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("linked"), bool):
            return web.json_response({"detail": "linked(true/false)가 필요합니다."}, status=422)
        link.update(linked=body["linked"])
        return web.json_response(link.status())

    async def put_token(request: web.Request) -> web.Response:
        body = await request.json()
        token = body.get("token") if isinstance(body, dict) else None
        backend = _http_backend(body.get("backend") if isinstance(body, dict) else None, request.headers.get("Origin"))
        if not isinstance(token, str) or token.count(".") != 2 or backend is None:
            return web.json_response({"detail": "token 과 backend(http/https 주소)가 필요합니다."}, status=422)
        if token != link.state.token or backend != link.state.backend:
            link.rejected_token = None
            link.update(token=token, backend=backend)
        return web.json_response(link.status())

    async def delete_token(request: web.Request) -> web.Response:
        body = await request.json()
        if isinstance(body, dict) and body.get("token") and body.get("token") == link.state.token:
            link.update(token=None)
        return web.json_response(link.status())

    def key_store():
        if link.keys is None:
            raise web.HTTPServiceUnavailable(text='{"detail": "키 저장소가 없습니다."}', content_type="application/json")
        return link.keys

    async def get_keys(request: web.Request) -> web.Response:
        return web.json_response({"keys": key_store().status(), "fields": {p: [n for n, _ in f] for p, f in FIELDS.items()}})

    async def put_keys(request: web.Request) -> web.Response:
        body = await request.json()
        provider = body.get("provider") if isinstance(body, dict) else None
        values = body.get("values") if isinstance(body, dict) else None
        if provider not in FIELDS or not isinstance(values, dict) or not all(isinstance(v, (str, type(None))) for v in values.values()):
            return web.json_response({"detail": "provider 와 values({칸: 문자열})가 필요합니다."}, status=422)
        try:
            key_store().set(provider, values)
        except ValueError as exc:
            return web.json_response({"detail": str(exc)}, status=422)
        return web.json_response({"keys": key_store().status()})

    async def delete_keys(request: web.Request) -> web.Response:
        body = await request.json()
        provider = body.get("provider") if isinstance(body, dict) else None
        if provider not in FIELDS:
            return web.json_response({"detail": "provider 가 필요합니다."}, status=422)
        key_store().clear(provider)
        return web.json_response({"keys": key_store().status()})

    async def shutdown(request: web.Request) -> web.Response:
        if request.headers.get(CONTROL_HEADER) != "1":
            return web.json_response({"detail": f"{CONTROL_HEADER} 헤더가 필요합니다."}, status=403)
        asyncio.get_running_loop().call_later(0.2, lambda: asyncio.ensure_future(_call(stop)))
        return web.json_response({"status": "stopping"})

    app = web.Application(middlewares=[guard], client_max_size=64 * 1024)
    app.add_routes([
        web.get("/health", health),
        web.get("/link", get_link), web.post("/link", set_link),
        web.post("/user-token", put_token), web.delete("/user-token", delete_token),
        web.get("/keys", get_keys), web.put("/keys", put_keys), web.delete("/keys", delete_keys),
        web.post("/shutdown", shutdown),
    ])
    return app


async def _call(fn) -> None:
    result = fn()
    if asyncio.iscoroutine(result):
        await result
