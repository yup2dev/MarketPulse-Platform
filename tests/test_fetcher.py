"""로컬 Fetcher — 서버 풀(app/realtime · /ws/fetcher) 과 exe(worker) 가 맞물리는가."""
import asyncio
import json
import math
import socket
import threading
import time
from datetime import date
from typing import Any, Optional

import httpx
import pytest
from fastapi.testclient import TestClient

from MarketPulsePlatform.app.realtime import FetcherPool, Worker
from MarketPulsePlatform.core.abstract import LocalFetcher, Target
from MarketPulsePlatform.core.common.errors import EmptyDataError, FetcherOfflineError, FetcherTimeoutError, MpError
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteQueryParams
from MarketPulsePlatform.providers.models.yahoo.quote import YahooEquityQuoteFetcher
from MarketPulsePlatform.worker import __version__, catalog, local_api, runner
from MarketPulsePlatform.worker.link import Link, socket_url
from MarketPulsePlatform.worker.state import State

from conftest import register

QUOTE = "/api/data/yahoo/EquityQuote"


@pytest.fixture
def local_open(monkeypatch):
    """local 조회의 위젯 게이트를 끈다 (이 테스트는 통로만 본다)."""
    from MarketPulsePlatform.app import deps

    monkeypatch.setenv("WIDGET_GATE_LOCAL", "off")
    deps.reset()


def tokens(client, email="a@example.com") -> tuple[dict[str, str], str]:
    body = register(client, email).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["fetcher_token"]


def hello(token, models=("yahoo/EquityQuote",)) -> dict[str, Any]:
    return {"type": "hello", "token": token, "version": "1.0.0", "models": list(models)}


# ── 서버: /ws/fetcher · 풀 ─────────────────────────────────────
def test_socket_rejects_bad_token(client):
    with client.websocket_connect("/ws/fetcher") as ws:
        ws.send_json(hello("not-a-token"))
        assert ws.receive_json()["type"] == "rejected"


def test_access_token_is_not_a_fetcher_token(client):
    headers, _ = tokens(client)
    with client.websocket_connect("/ws/fetcher") as ws:
        ws.send_json(hello(headers["Authorization"].split()[1]))
        assert ws.receive_json()["type"] == "rejected"


def test_status_shows_my_worker_only(client):
    assert client.get("/api/fetcher/status").status_code == 401
    mine, token = tokens(client)
    other, _ = tokens(client, "b@example.com")
    assert client.get("/api/fetcher/status", headers=mine).json() == {"connected": False, "workers": []}
    with client.websocket_connect("/ws/fetcher") as ws:
        ws.send_json(hello(token))
        assert ws.receive_json()["type"] == "welcome"
        body = client.get("/api/fetcher/status", headers=mine).json()
        assert body["connected"] and body["workers"] == [{"version": "1.0.0", "models": ["yahoo/EquityQuote"]}]
        assert client.get("/api/fetcher/status", headers=other).json()["connected"] is False
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
    assert client.get("/api/fetcher/status", headers=mine).json()["connected"] is False


def _answer_one(client, headers, reply, models=("yahoo/EquityQuote",)):
    """웹소켓 워커 하나를 붙이고, 다른 스레드에서 조회 → 들어온 request 에 reply(request) 로 답한다."""
    _, token = headers
    out: dict[str, Any] = {}
    with client.websocket_connect("/ws/fetcher") as ws:
        ws.send_json(hello(token, models))
        assert ws.receive_json()["type"] == "welcome"
        t = threading.Thread(target=lambda: out.setdefault("r", client.get(QUOTE, params={"symbol": "AAPL"}, headers=headers[0])))
        t.start()
        if reply is not None:
            request = ws.receive_json()
            out["request"] = request
            ws.send_json(reply(request))
        t.join(10)
    return out


def test_local_query_runs_on_my_worker(local_open):
    from MarketPulsePlatform.app.main import app

    with TestClient(app) as c:
        out = _answer_one(c, tokens(c), lambda req: {"type": "result", "id": req["id"],
                                                    "data": [{"symbol": "AAPL", "last_price": 190.5}]})
    req = out["request"]
    assert (req["provider"], req["model"], req["query"]["symbol"]) == ("yahoo", "EquityQuote", "AAPL")
    r = out["r"]
    assert r.status_code == 200, r.text
    assert r.json()["results"][0]["symbol"] == "AAPL" and r.json()["results"][0]["last_price"] == 190.5   # 검증은 서버가


def test_worker_error_comes_back_as_is(local_open):
    from MarketPulsePlatform.app.main import app

    with TestClient(app) as c:
        out = _answer_one(c, tokens(c), lambda req: {"type": "error", "id": req["id"],
                                                    "error": {"status_code": 404, "code": "empty_data", "message": "없음"}})
    assert out["r"].status_code == 404 and out["r"].json()["detail"]["code"] == "empty_data"


def test_worker_that_does_not_know_the_model_is_outdated(local_open):
    from MarketPulsePlatform.app.main import app

    with TestClient(app) as c:
        out = _answer_one(c, tokens(c), None, models=())
    assert out["r"].status_code == 503 and out["r"].json()["detail"]["code"] == "fetcher_outdated"


def test_no_worker_is_offline(local_open, client):
    headers, _ = tokens(client)
    r = client.get(QUOTE, params={"symbol": "AAPL"}, headers=headers)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "fetcher_offline"


def test_pool_times_out_and_fails_pending_on_disconnect():
    async def scenario():
        pool = FetcherPool(timeout=0.05)

        async def silent(_):
            return None

        worker = Worker("u1", "1.0.0", frozenset({"yahoo/EquityQuote"}), silent)
        pool.add(worker)
        with pytest.raises(FetcherTimeoutError):
            await pool.call("u1", "yahoo", "EquityQuote", {})
        assert worker.pending == {}
        pool.timeout = 5
        call = asyncio.create_task(pool.call("u1", "yahoo", "EquityQuote", {}))
        await asyncio.sleep(0.01)
        pool.remove(worker)
        with pytest.raises(FetcherOfflineError):
            await call
        with pytest.raises(FetcherOfflineError):
            await pool.call("u1", "yahoo", "EquityQuote", {})

    asyncio.run(scenario())


# ── exe: 실행할 모델 · 요청 실행 ───────────────────────────────
def test_catalog_has_every_local_fetcher():
    found = catalog.local_fetchers()
    assert "yahoo/EquityQuote" in found and all(f.target == Target.LOCAL for f in found.values())


class _Fake(LocalFetcher[EquityQuoteQueryParams, list[dict]]):
    calls: list = []

    @staticmethod
    def transform_query(params):
        return EquityQuoteQueryParams(**params)

    @staticmethod
    def extract_data(query, credentials, **kwargs):
        _Fake.calls.append(credentials)
        if query.symbol == "NONE":
            raise EmptyDataError()
        if query.symbol == "BOOM":
            raise RuntimeError("yfinance 가 터졌다")
        return [{"symbol": query.symbol, "day": date(2026, 1, 2), "pe": math.nan}]

    @staticmethod
    def transform_data(query, data, **kwargs):
        return data


def _run(message):
    return asyncio.run(runner.run({"yahoo/EquityQuote": _Fake}, message))


def test_runner_result_is_json_and_gets_no_keys():
    out = _run({"id": "1", "provider": "yahoo", "model": "EquityQuote", "query": {"symbol": "AAPL"}})
    assert out == {"type": "result", "id": "1", "data": [{"symbol": "AAPL", "day": "2026-01-02", "pe": None}]}
    assert _Fake.calls[-1] is None
    json.dumps(out, allow_nan=False)


@pytest.mark.parametrize("message, code, status", [
    ({"provider": "yahoo", "model": "Nope", "query": {}}, "fetcher_outdated", 503),
    ({"provider": "yahoo", "model": "EquityQuote", "query": {}}, "invalid_params", 422),
    ({"provider": "yahoo", "model": "EquityQuote", "query": {"symbol": "NONE"}}, "empty_data", 404),
    ({"provider": "yahoo", "model": "EquityQuote", "query": {"symbol": "BOOM"}}, "upstream_error", 502),
])
def test_runner_errors_become_error_messages(message, code, status):
    out = _run({"id": "9", **message})
    assert out["type"] == "error" and out["id"] == "9"
    assert (out["error"]["code"], out["error"]["status_code"]) == (code, status)


def test_socket_url():
    assert socket_url("https://api.example.com/") == "wss://api.example.com/ws/fetcher"
    assert socket_url("http://localhost:5173") == "ws://localhost:5173/ws/fetcher"


# ── exe: 127.0.0.1:8765 창구 ───────────────────────────────────
ORIGIN = "https://finance.dns-co.kr"
JWT = "aaa.bbb.ccc"


def _local(tmp_path, scenario):
    from aiohttp.test_utils import TestClient as AioClient, TestServer

    async def main():
        link = Link(State(), tmp_path / "state.json", {})
        stopped = asyncio.Event()
        async with AioClient(TestServer(local_api.make_app(link, stopped.set))) as c:
            await scenario(c, link, stopped)

    asyncio.run(main())


def test_local_health_is_public_and_the_rest_needs_an_allowed_origin(tmp_path):
    async def scenario(c, link, stopped):
        r = await c.get("/health", headers={"Origin": "https://evil.example"})
        assert r.status == 200 and (await r.json())["version"] == __version__ and r.headers["Access-Control-Allow-Origin"] == "*"
        r = await c.get("/link", headers={"Origin": "https://evil.example"})
        assert r.status == 403
        r = await c.post("/user-token", json={"token": JWT, "backend": "https://evil.example"}, headers={"Origin": "https://evil.example"})
        assert r.status == 403 and link.state.token is None
        r = await c.options("/user-token", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        assert "Access-Control-Allow-Origin" not in r.headers
        r = await c.options("/user-token", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
        assert r.headers["Access-Control-Allow-Origin"] == ORIGIN and r.headers["Access-Control-Allow-Private-Network"] == "true"

    _local(tmp_path, scenario)


def test_local_token_link_and_shutdown(tmp_path):
    async def scenario(c, link, stopped):
        h = {"Origin": ORIGIN}
        r = await c.post("/user-token", json={"token": JWT, "backend": "https://api.example.com/"}, headers=h)
        assert r.status == 200 and (await r.json())["logged_in"] is True
        assert State.load(tmp_path / "state.json") == State(token=JWT, backend="https://api.example.com", linked=True)
        assert (await c.post("/user-token", json={"token": "x", "backend": "ftp://x"}, headers=h)).status == 422
        await c.delete("/user-token", json={"token": "other.token.value"}, headers=h)
        assert link.state.token == JWT                                       # 남의 토큰으로는 안 지워진다
        await c.delete("/user-token", json={"token": JWT}, headers=h)
        assert link.state.token is None
        r = await c.post("/link", json={"linked": False}, headers=h)
        assert (await r.json())["linked"] is False and State.load(tmp_path / "state.json").linked is False
        assert (await c.post("/shutdown", headers=h)).status == 403          # 헤더 없이는 못 끈다
        assert (await c.post("/shutdown", headers={**h, "X-MarketPulse-Control": "1"})).status == 200
        await asyncio.wait_for(stopped.wait(), 2)

    _local(tmp_path, scenario)


def test_token_without_backend_uses_the_page_origin(tmp_path):
    async def scenario(c, link, stopped):
        await c.post("/user-token", json={"token": JWT, "backend": ""}, headers={"Origin": "http://localhost:5173"})
        assert link.state.backend == "http://localhost:5173"

    _local(tmp_path, scenario)


# ── 끝에서 끝: 실제 서버(uvicorn) ↔ exe 의 Link ───────────────────
class _QuoteFromPc(YahooEquityQuoteFetcher):
    @staticmethod
    def extract_data(query, credentials, **kwargs):
        return [{"symbol": query.symbol, "last_price": 101.0}]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_exe_link_serves_a_real_server(local_open, tmp_path):
    import uvicorn

    from MarketPulsePlatform.app.main import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        body = httpx.post(f"{base}/api/auth/register", json={"email": "pc@example.com", "password": "password1", "username": "u_pc"}).json()
        headers = {"Authorization": f"Bearer {body['access_token']}"}

        async def scenario() -> Optional[httpx.Response]:
            link = Link(State(token=body["fetcher_token"], backend=base), tmp_path / "state.json", {"yahoo/EquityQuote": _QuoteFromPc})
            task = asyncio.create_task(link.run_forever())
            try:
                async with httpx.AsyncClient(base_url=base, headers=headers, timeout=10) as http:
                    for _ in range(100):
                        if (await http.get("/api/fetcher/status")).json()["connected"]:
                            break
                        await asyncio.sleep(0.05)
                    assert link.connected
                    return await http.get(QUOTE, params={"symbol": "MSFT"})
            finally:
                task.cancel()

        r = asyncio.run(scenario())
        assert r.status_code == 200, r.text
        assert r.json()["results"][0] == {**r.json()["results"][0], "symbol": "MSFT", "last_price": 101.0}
    finally:
        server.should_exit = True
        thread.join(5)
