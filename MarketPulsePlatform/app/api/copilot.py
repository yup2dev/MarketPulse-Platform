"""Copilot — 오른쪽 AI 패널 (web/src/app/CopilotPanel.jsx) 의 백엔드.

  GET  /api/copilot/status     {enabled, mode, model, mcp} — mode proxy(ANTHROPIC_BASE_URL) · api(ANTHROPIC_API_KEY) · None
  POST /api/copilot/chat       SSE. body {messages:[{role, content}], context:{path, symbol}}
                               이벤트 text · tool · tool_result · widget · error (services/copilot)
  POST /api/copilot/mcp-token  사용자의 Claude(Claude Code · Desktop)가 /api/mcp 에 붙일 연결 토큰 (api/mcp.py)

패널은 게이트웨이나 운영자 키가 있을 때만 켠다. 둘 다 없으면 화면은 MCP 연결 안내를 보인다 — 사용자 자신의 Claude 가
플랫폼 도구를 부르므로 서버에는 Anthropic 키가 필요 없다.
로그인한 사용자만 쓴다 — 패널은 사용자마다 한 시간에 COPILOT_HOURLY_LIMIT 번까지.
"""
import json
from typing import Any, AsyncIterator, Literal, Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app import auth
from MarketPulsePlatform.app.deps import get_context, get_current_user
from MarketPulsePlatform.app.services.copilot import chat_events, check_quota
from MarketPulsePlatform.app.settings import get_settings
from MarketPulsePlatform.core.common import InvalidParamsError, RateLimitError, ServiceUnavailableError
from MarketPulsePlatform.core.query import CommandContext

router = APIRouter(prefix="/api/copilot", tags=["copilot"])

MAX_HISTORY = 30               # 모델에게 보낼 최근 메시지 수


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=20000)


class ChatContext(BaseModel):
    path: Optional[str] = Field(default=None, max_length=200)
    symbol: Optional[str] = Field(default=None, max_length=30)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=200)
    context: ChatContext = Field(default_factory=ChatContext)
    provider: Optional[str] = Field(default=None, description="무시한다 — 서버는 Claude 하나다")


def history(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """최근 메시지만, 빈 글은 빼고, 첫 메시지는 user 로 (API 규칙)."""
    rows = [{"role": m.role, "content": m.content.strip()} for m in messages if m.content.strip()][-MAX_HISTORY:]
    while rows and rows[0]["role"] != "user":
        rows.pop(0)
    return rows


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.get("/status")
def status() -> dict[str, Any]:
    s = get_settings()
    mode = s.copilot_mode
    return {"enabled": mode is not None, "mode": mode, "provider": "anthropic" if mode else None,
            "model": s.copilot_model if mode else None, "mcp": {"path": "/api/mcp", "token_days": s.mcp_token_days}}


@router.post("/chat")
async def chat(body: ChatRequest, ctx: CommandContext = Depends(get_context),
               user: User = Depends(get_current_user)) -> StreamingResponse:
    settings = get_settings()
    if settings.copilot_mode is None:
        raise ServiceUnavailableError("화면 Copilot 이 꺼져 있습니다 — MCP 로 내 Claude 에 연결해 쓰세요.")
    messages = history(body.messages)
    if not messages or messages[-1]["role"] != "user":
        raise InvalidParamsError("마지막 메시지는 사용자의 질문이어야 합니다.")
    check_quota(user.user_id, settings.copilot_hourly_limit)

    async def stream() -> AsyncIterator[str]:
        async for event, data in chat_events(messages, body.context.model_dump(), ctx, settings):
            yield sse(event, data)
        yield sse("done", {})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/mcp-token")
def mcp_token(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """MCP 연결 토큰 — 이 토큰을 가진 Claude 는 내 관심종목 · 포트폴리오를 읽을 수 있다 (쓰기 도구는 없다)."""
    s = get_settings()
    return {"token": auth.issue_mcp(user.user_id, s), "expires_days": s.mcp_token_days, "path": "/api/mcp"}
