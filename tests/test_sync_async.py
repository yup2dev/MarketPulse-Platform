"""동기 · 비동기 조회 — extract_data / aextract_data 를 부르는 쪽이 방식을 골라 쓴다."""
import asyncio
import io
import json
import threading
import urllib.error

import pytest

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core import (
    ComputeFetcher, Data, MemoryCache, Provider, QueryExecutor, QueryParams, RateLimitError, Registry, UnauthorizedError,
    add_warning,
)
from MarketPulsePlatform.core.query import CachePolicy

CALLS: list[str] = []


class Q(QueryParams):
    n: int = 1


class Row(Data):
    via: str
    n: int


class Both(ComputeFetcher[Q, list[Row]]):
    """동기 · 비동기 둘 다."""

    @staticmethod
    def transform_query(params):
        return Q(**params)

    @staticmethod
    def extract_data(query, credentials, **kwargs):
        CALLS.append("extract_data")
        add_warning("동기 경고")
        return [{"via": "sync", "n": query.n}]

    @staticmethod
    async def aextract_data(query, credentials, **kwargs):
        CALLS.append("aextract_data")
        return [{"via": "async", "n": query.n}]


    @staticmethod
    def transform_data(query, data, **kwargs):
        return [Row.model_validate(d) for d in data]


class AsyncOnly(ComputeFetcher[Q, list[Row]]):
    """비동기만."""

    @staticmethod
    def transform_query(params):
        return Q(**params)

    @staticmethod
    async def aextract_data(query, credentials, **kwargs):
        await asyncio.sleep(0)
        return [{"via": "async", "n": query.n}]

    @staticmethod
    def transform_data(query, data, **kwargs):
        return [Row.model_validate(d) for d in data]


class SyncOnly(ComputeFetcher[Q, list[Row]]):
    """동기만 — 어느 스레드에서 돌았는지 남긴다."""

    thread: int = 0

    @staticmethod
    def transform_query(params):
        return Q(**params)

    @staticmethod
    def extract_data(query, credentials, **kwargs):
        SyncOnly.thread = threading.get_ident()
        return [{"via": "sync", "n": query.n}]

    @staticmethod
    def transform_data(query, data, **kwargs):
        return [Row.model_validate(d) for d in data]


def executor(**kw) -> QueryExecutor:
    reg = Registry()
    reg.add(Provider(name="demo", cache_ttl=60, fetcher_dict={"Both": Both, "AsyncOnly": AsyncOnly, "SyncOnly": SyncOnly}))
    return QueryExecutor(reg, **kw)


def rows(res):
    return [r["via"] for r in res.to_records()]


# ── Fetcher 직접 ───────────────────────────────────────
def test_fetcher_picks_method_by_mode():
    CALLS.clear()
    assert [r.via for r in asyncio.run(Both.fetch_data({}))] == ["async"]
    assert [r.via for r in Both.fetch_data_sync({})] == ["sync"]
    assert CALLS == ["aextract_data", "extract_data"]


def test_sync_call_of_async_only_fetcher_without_loop():
    assert AsyncOnly.fetch_data_sync({"n": 3})[0].n == 3


def test_sync_call_inside_running_loop_still_works():
    """노트북 · async 함수 안에서 동기 API 를 불러도 된다 (다른 스레드에 루프를 띄운다)."""
    async def inside():
        return AsyncOnly.fetch_data_sync({"n": 5})

    assert asyncio.run(inside())[0].n == 5


def test_async_call_of_sync_only_fetcher_runs_in_worker_thread():
    asyncio.run(SyncOnly.fetch_data({}))
    assert SyncOnly.thread != threading.get_ident()


# ── 실행기 ─────────────────────────────────────────────
def test_executor_modes():
    ex = executor()
    assert rows(asyncio.run(ex.execute("demo", "Both", {}))) == ["async"]
    assert rows(asyncio.run(ex.execute("demo", "Both", {}, mode="sync"))) == ["sync"]
    res = ex.execute_sync("demo", "Both", {})
    assert rows(res) == ["sync"]
    assert [w.message for w in res.warnings] == ["동기 경고"]     # 동기 경로에서도 경고가 모인다


def test_execute_sync_for_each_kind():
    ex = executor()
    assert ex.execute_sync("demo", "AsyncOnly", {"n": 2}).to_records()[0]["n"] == 2
    assert ex.execute_sync("demo", "SyncOnly", {"n": 4}).to_records()[0]["n"] == 4


def test_execute_sync_uses_cache_across_calls():
    CALLS.clear()
    ex = executor(cache=MemoryCache(), cache_policy=CachePolicy(providers=frozenset({"demo"})))
    first = ex.execute_sync("demo", "Both", {"n": 9})
    second = ex.execute_sync("demo", "Both", {"n": 9})
    assert (first.extra["cache"], second.extra["cache"]) == ("miss", "hit") and CALLS == ["extract_data"]


# ── FRED (둘 다 구현) ───────────────────────────────────
def test_fred_sync_and_async_give_same_rows(monkeypatch, fake_fred):
    from MarketPulsePlatform.providers.models.fred import fred_provider

    def fake_sync(url, *, params=None, **_):
        if url.endswith("/fred/series"):
            return {"seriess": [{"title": "DGS10 title", "units": "Percent", "frequency": "Daily"}]}
        return {"observations": [{"date": "2026-11-02", "value": "4.10"}, {"date": "2026-11-03", "value": "."}]}

    monkeypatch.setattr(http, "make_json_request", fake_sync)
    reg = Registry()
    reg.add(fred_provider)
    ex = QueryExecutor(reg)
    a = asyncio.run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, {"fred_api_key": "k"}))
    s = ex.execute_sync("fred", "FredSeries", {"symbol": "DGS10"}, {"fred_api_key": "k"})
    assert a.to_records() == s.to_records() and len(fake_fred) == 1
    assert a.extra["metadata"] == s.extra["metadata"]


# ── 동기 HTTP ───────────────────────────────────────────
class FakeResponse(io.BytesIO):
    class headers:
        @staticmethod
        def get_content_charset():
            return "utf-8"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_make_json_request_success_and_errors(monkeypatch):
    seen = []

    def ok(req, timeout):
        seen.append(req.full_url)
        return FakeResponse(json.dumps({"가": 1}).encode())

    monkeypatch.setattr(http.urllib.request, "urlopen", ok)
    assert http.make_json_request("https://x.test/a", params={"q": "한"}) == {"가": 1}
    assert seen == ["https://x.test/a?q=%ED%95%9C"]

    for status, error in ((401, UnauthorizedError), (429, RateLimitError), (500, http.HttpStatusError)):
        def fail(req, timeout, status=status):
            raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO(b"oops"))

        monkeypatch.setattr(http.urllib.request, "urlopen", fail)
        with pytest.raises(error):
            http.make_json_request("https://x.test/a")
