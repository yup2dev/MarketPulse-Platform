"""MCP 서버 — 사용자 자신의 Claude(Claude Code · Claude Desktop)가 플랫폼 도구를 부른다. 서버에는 Anthropic 키가 없다.

  POST /api/mcp     Streamable HTTP(상태 없음) · JSON-RPC 2.0 — initialize · ping · tools/list · tools/call
  GET · DELETE      405 (서버가 먼저 보내는 스트림 · 세션이 없다)

인증: Authorization: Bearer <MCP 토큰> — 화면 Copilot 패널에서 만든다 (POST /api/copilot/mcp-token, 기본 30일).
도구는 읽기만 (services/copilot.MCP_TOOL_NAMES) — get_data 는 /api/data/{p}/{m} 과 같은 길(게이트 · 캐시 · 오류).
사용자마다 한 시간에 MCP_HOURLY_LIMIT 번까지.

  claude mcp add --transport http marketpulse https://<API 주소>/api/mcp --header "Authorization: Bearer <토큰>"
"""
from typing import Any, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from MarketPulsePlatform.app import auth
from MarketPulsePlatform.app.deps import get_app_sessions, get_context
from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.services.copilot import MCP_INSTRUCTIONS, MCP_TOOL_NAMES, check_quota, mcp_tools, run_tool
from MarketPulsePlatform.app.settings import get_settings
from MarketPulsePlatform.core.common import MpError

router = APIRouter(prefix="/api/mcp", tags=["mcp"])

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
SERVER_INFO = {"name": "marketpulse", "title": "MarketPulse", "version": "1.0.0"}
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602


def _unauthorized(message: str) -> JSONResponse:
    return JSONResponse({"error": "unauthorized", "message": message}, status_code=401,
                        headers={"WWW-Authenticate": 'Bearer realm="marketpulse-mcp"'})


def _user_id(request: Request) -> tuple[Optional[str], Optional[JSONResponse]]:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None, _unauthorized("MCP 토큰이 필요합니다 — Copilot 패널에서 만드세요.")
    try:
        user_id = auth.read_token(token.strip(), get_settings(), auth.MCP)["sub"]
    except MpError as e:
        return None, _unauthorized(str(e))
    with get_app_sessions()() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return None, _unauthorized("토큰의 사용자가 없거나 비활성입니다.")
    return user_id, None


def _origin_ok(request: Request) -> bool:
    """브라우저에서 온 요청은 허용한 프론트 주소만 (DNS 리바인딩 막기). Claude 클라이언트는 Origin 을 붙이지 않는다."""
    origin = request.headers.get("origin")
    return origin is None or origin.rstrip("/") in get_settings().cors_origins


def _result(id_: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _error(id_: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


async def handle(message: Any, user_id: str) -> Optional[dict[str, Any]]:
    """JSON-RPC 메시지 하나 → 응답 (알림 · 응답 메시지면 None)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, INVALID_REQUEST, "JSON-RPC 2.0 메시지가 아닙니다")
    method, id_ = message.get("method"), message.get("id")
    if "id" not in message or method is None:          # 알림(notifications/*) · 클라이언트의 응답
        return None
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _error(id_, INVALID_PARAMS, "params 는 객체여야 합니다")

    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(id_, {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": MCP_INSTRUCTIONS,
        })
    if method == "ping":
        return _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": mcp_tools()})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in MCP_TOOL_NAMES:
            return _error(id_, INVALID_PARAMS, f"없는 도구입니다: {name}")
        try:
            check_quota(f"mcp:{user_id}", get_settings().mcp_hourly_limit, what="MCP 도구 호출")
        except MpError as e:
            return _result(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        text, is_error, _ = await run_tool(name, args, get_context(user_id=user_id))
        return _result(id_, {"content": [{"type": "text", "text": text}], "isError": is_error})
    return _error(id_, METHOD_NOT_FOUND, f"지원하지 않는 메서드입니다: {method}")


@router.post("")
async def mcp(request: Request) -> Response:
    if not _origin_ok(request):
        return JSONResponse({"error": "forbidden", "message": "허용하지 않은 Origin 입니다."}, status_code=403)
    user_id, denied = _user_id(request)
    if denied is not None:
        return denied
    try:
        message = await request.json()
    except ValueError:
        return JSONResponse(_error(None, PARSE_ERROR, "JSON 을 읽을 수 없습니다"), status_code=400)
    if isinstance(message, list):
        return JSONResponse(_error(None, INVALID_REQUEST, "묶음(batch) 요청은 받지 않습니다"), status_code=400)
    reply = await handle(message, user_id)
    if reply is None:
        return Response(status_code=202)
    return JSONResponse(reply)


@router.get("", include_in_schema=False)
@router.delete("", include_in_schema=False)
def no_stream() -> Response:
    return Response(status_code=405, headers={"Allow": "POST"})
