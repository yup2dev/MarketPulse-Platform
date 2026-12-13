"""Copilot — 가짜 Claude 클라이언트로 도구 루프 · SSE 경로 · 한도를 본다 (네트워크 없음)."""
import asyncio
from types import SimpleNamespace

import pytest

from MarketPulsePlatform.app.api import copilot as api
from MarketPulsePlatform.app.services import copilot as svc
from MarketPulsePlatform.app.settings import Settings
from MarketPulsePlatform.core.query import CommandContext


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, inp):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=inp)


def message(stop, *content):
    return SimpleNamespace(stop_reason=stop, content=list(content))


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def gen():
            for b in self.msg.content:
                if b.type == "text":
                    yield SimpleNamespace(type="text", text=b.text)
        return gen()

    async def get_final_message(self):
        return self.msg


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})
        return FakeStream(self.replies.pop(0))


def run(client, question="질문", context=None, user_id=None):
    async def collect():
        ctx = CommandContext(executor=None, user_id=user_id)
        return [e async for e in svc.chat_events([{"role": "user", "content": question}], context or {}, ctx,
                                                 Settings(anthropic_api_key="k"), client=client)]
    return asyncio.run(collect())


def test_tool_loop_streams_text_tools_and_widget():
    rows = [{"d": "2026-12-01", "v": 1}, {"d": "2026-12-02", "v": 2}]
    client = FakeClient(
        message("tool_use", text("확인해 볼게요. "), tool_use("t1", "describe_model", {"provider": "db", "model": "EquityScreener"}),
                tool_use("t2", "create_dataset_widget", {"title": "추이", "rows": rows,
                                                         "chart_hint": {"type": "line", "x_key": "d", "y_keys": ["v", "nope"]}})),
        message("end_turn", text("끝났습니다.")),
    )
    events = run(client, context={"path": "/stock", "symbol": "AAPL"})
    kinds = [e for e, _ in events]
    assert kinds == ["text", "tool", "tool_result", "tool", "widget", "text"]
    assert events[1][1] == {"name": "describe_model", "input": {"path": "/data/db/EquityScreener/schema"}}
    widget = events[4][1]
    assert widget["widget_type"].startswith("copilot/") and widget["rows"] == rows
    assert widget["chart_hint"] == {"type": "line", "x_key": "d", "y_keys": ["v"]}      # 없는 칸은 버린다

    first, second = client.calls
    assert first["model"] == "claude-opus-5-5" and first["fallbacks"] == "default"
    assert all(t["eager_input_streaming"] for t in first["tools"])
    assert "화면에서 고른 종목: AAPL" in first["system"][1]["text"] and "cache_control" in first["system"][0]
    results = second["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert '"name":"market_cap_min"' in results[0]["content"] and "is_error" not in results[0]


def test_bad_tool_input_is_error_result_not_crash():
    client = FakeClient(
        message("tool_use", tool_use("t1", "add_widget", {"widget_type": 3}), tool_use("t2", "nope", {})),
        message("end_turn", text("ok")),
    )
    events = run(client)
    assert [d for e, d in events if e == "tool_result"] == [{"ok": False}, {"ok": False}]
    results = client.calls[1]["messages"][-1]["content"]
    assert all(r["is_error"] for r in results) and "INVALID_INPUT" in results[0]["content"]


def test_my_data_needs_login_and_refusal_stops():
    client = FakeClient(message("tool_use", tool_use("t1", "my_portfolios", {})), message("refusal"))
    events = run(client)
    assert events[-1] == ("error", {"message": "이 요청에는 답할 수 없습니다."})
    assert "로그인" in client.calls[1]["messages"][-1]["content"][0]["content"]


def test_turn_limit(monkeypatch):
    monkeypatch.setattr(svc, "MAX_TURNS", 2)
    client = FakeClient(*[message("tool_use", tool_use(f"t{i}", "list_widgets", {})) for i in range(2)])
    events = run(client)
    assert events[-1][0] == "error" and len(client.calls) == 2


def test_history_and_quota():
    msgs = [api.ChatMessage(role="assistant", content="안녕"), api.ChatMessage(role="user", content=" q "),
            api.ChatMessage(role="assistant", content=""), api.ChatMessage(role="user", content="q2")]
    assert api.history(msgs) == [{"role": "user", "content": "q"}, {"role": "user", "content": "q2"}]
    svc._calls.clear()
    svc.check_quota("u", 2, now=0)
    svc.check_quota("u", 2, now=1)
    with pytest.raises(Exception) as e:
        svc.check_quota("u", 2, now=2)
    assert e.value.status_code == 429
    svc.check_quota("u", 2, now=svc.HOUR + 5)      # 한 시간이 지나면 다시
    svc.check_quota("u", 0, now=3)                 # 0 = 제한 없음


def test_status_and_chat_endpoint(client, login, monkeypatch):
    assert client.get("/api/copilot/status").json()["enabled"] is False
    body = {"messages": [{"role": "user", "content": "hi"}], "context": {"path": "/"}}
    assert client.post("/api/copilot/chat", json=body).status_code == 401
    headers = login()
    assert client.post("/api/copilot/chat", json=body, headers=headers).status_code == 503

    monkeypatch.setattr(api, "get_settings", lambda: Settings(anthropic_api_key="k", copilot_hourly_limit=1))

    async def fake_events(messages, context, ctx, settings):
        assert messages == [{"role": "user", "content": "hi"}] and ctx.user_id
        yield "text", {"delta": "안녕"}

    monkeypatch.setattr(api, "chat_events", fake_events)
    svc._calls.clear()
    st = client.get("/api/copilot/status").json()
    assert st["enabled"] is True and st["mode"] == "api" and st["model"] == "claude-opus-5-5"
    r = client.post("/api/copilot/chat", json=body, headers=headers)
    assert r.headers["content-type"].startswith("text/event-stream")
    assert 'event: text\ndata: {"delta": "안녕"}' in r.text and "event: done" in r.text
    assert client.post("/api/copilot/chat", json=body, headers=headers).status_code == 429
    monkeypatch.setattr(api, "get_settings", lambda: Settings(anthropic_base_url="http://gw.local"))
    assert client.get("/api/copilot/status").json()["mode"] == "proxy"


def test_settings_copilot_mode_and_proxy_client():
    assert Settings().copilot_mode is None
    assert Settings(anthropic_api_key="k").copilot_mode == "api"
    s = Settings.from_env({"ANTHROPIC_BASE_URL": "http://gw.local/", "ANTHROPIC_AUTH_TOKEN": "gw-secret-123"})
    assert s.copilot_mode == "proxy" and s.anthropic_base_url == "http://gw.local" and "gw-secret-123" not in repr(s)
    c = svc.make_client(s)
    assert str(c.base_url).startswith("http://gw.local") and c.auth_token == "gw-secret-123"
    c = svc.make_client(Settings(anthropic_base_url="http://gw.local"))      # 토큰 없는 게이트웨이 — 자리표시 키
    assert c.api_key == "gateway"


# ── MCP ─────────────────────────────────────────────────────────────────────
def rpc(client, headers, method, params=None, id_=1):
    body = {"jsonrpc": "2.0", "method": method, **({"id": id_} if id_ is not None else {}), **({"params": params} if params else {})}
    return client.post("/api/mcp", json=body, headers=headers)


def test_mcp_needs_mcp_token(client, login):
    assert rpc(client, {}, "ping").status_code == 401
    headers = login()                                          # 접근 토큰은 MCP 토큰이 아니다
    r = rpc(client, headers, "ping")
    assert r.status_code == 401 and "Bearer" in r.headers["www-authenticate"]
    assert client.post("/api/copilot/mcp-token").status_code == 401


def test_mcp_initialize_list_and_call(client, login, monkeypatch):
    t = client.post("/api/copilot/mcp-token", headers=login()).json()
    assert t["path"] == "/api/mcp" and t["expires_days"] == 30
    h = {"Authorization": f"Bearer {t['token']}"}

    init = rpc(client, h, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}).json()["result"]
    assert init["protocolVersion"] == "2025-06-18" and init["serverInfo"]["name"] == "marketpulse" and "tools" in init["capabilities"]
    assert rpc(client, h, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-11-25"
    assert rpc(client, h, "notifications/initialized", id_=None).status_code == 202

    tools = rpc(client, h, "tools/list").json()["result"]["tools"]
    names = [x["name"] for x in tools]
    assert names == list(svc.MCP_TOOL_NAMES) and "add_widget" not in names
    assert all(x["annotations"]["readOnlyHint"] and x["inputSchema"]["type"] == "object" for x in tools)

    seen = {}

    async def fake_run(name, inp, ctx):
        seen.update(name=name, inp=inp, user=ctx.user_id)
        return "rows", False, None

    import MarketPulsePlatform.app.api.mcp as mcp_api
    monkeypatch.setattr(mcp_api, "run_tool", fake_run)
    r = rpc(client, h, "tools/call", {"name": "get_data", "arguments": {"provider": "db", "model": "StockList"}}).json()["result"]
    assert r == {"content": [{"type": "text", "text": "rows"}], "isError": False}
    assert seen["name"] == "get_data" and seen["user"]

    assert rpc(client, h, "tools/call", {"name": "add_widget", "arguments": {}}).json()["error"]["code"] == -32602
    assert rpc(client, h, "resources/list").json()["error"]["code"] == -32601
    assert client.post("/api/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}], headers=h).status_code == 400
    assert client.post("/api/mcp", content=b"{", headers={**h, "content-type": "application/json"}).status_code == 400
    assert client.get("/api/mcp", headers=h).status_code == 405
    assert rpc(client, {**h, "Origin": "https://evil.example"}, "ping").status_code == 403


def test_mcp_quota(client, login, monkeypatch):
    import MarketPulsePlatform.app.api.mcp as mcp_api
    t = client.post("/api/copilot/mcp-token", headers=login()).json()["token"]
    h = {"Authorization": f"Bearer {t}"}
    import dataclasses
    limited = dataclasses.replace(mcp_api.get_settings(), mcp_hourly_limit=1)     # 서명 키는 그대로
    monkeypatch.setattr(mcp_api, "get_settings", lambda: limited)

    async def fake_run(name, inp, ctx):
        return "ok", False, None

    monkeypatch.setattr(mcp_api, "run_tool", fake_run)
    svc._calls.clear()
    assert rpc(client, h, "tools/call", {"name": "list_models"}).json()["result"]["isError"] is False
    r = rpc(client, h, "tools/call", {"name": "list_models"}).json()["result"]
    assert r["isError"] is True and "한 시간" in r["content"][0]["text"]
