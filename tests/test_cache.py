"""캐시 — 허용 provider 의 서버 조회만, 캐시 먼저 → 없으면 조회 후 저장."""
import asyncio

import fakeredis
import pytest

from MarketPulsePlatform.core import (
    ComputeFetcher, Data, LocalFetcher, MemoryCache, NullCache, Provider, QueryExecutor, QueryParams, RedisCache,
    Registry, Target,
)
from MarketPulsePlatform.core.query import CachePolicy, LocalExtractor
from MarketPulsePlatform.providers.models.fred import fred_provider


def run(coro):
    return asyncio.run(coro)


def fred_executor(cache, providers=("fred",)) -> QueryExecutor:
    reg = Registry()
    reg.add(fred_provider)
    return QueryExecutor(reg, cache=cache, cache_policy=CachePolicy(providers=frozenset(providers)))


KEY = {"fred_api_key": "k"}


def test_second_call_is_a_hit(fake_fred):
    ex = fred_executor(MemoryCache())
    first = run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    second = run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    assert len(fake_fred) == 1
    assert (first.extra["cache"], second.extra["cache"]) == ("miss", "hit")
    # hit 도 원본과 같은 행 타입 · 경고
    assert type(second.results[0]) is type(first.results[0])
    assert second.to_records() == first.to_records()
    assert [w.message for w in second.warnings] == ["DGS10: 값이 없는 날짜 1개"]


def test_key_ignores_credentials_and_param_order(fake_fred):
    ex = fred_executor(MemoryCache())
    run(ex.execute("fred", "FredSeries", {"symbol": "DGS10", "start_date": "2026-11-01"}, {"fred_api_key": "a"}))
    res = run(ex.execute("fred", "FredSeries", {"start_date": "2026-11-01", "symbol": "DGS10"}, {"fred_api_key": "b"}))
    assert res.extra["cache"] == "hit" and len(fake_fred) == 1


def test_key_format_and_alias_normalization():
    from MarketPulsePlatform.providers.models.fred.series import FredSeriesFetcher

    policy = CachePolicy(prefix="mp:v2")
    key = policy.key("fred", "FredSeries", FredSeriesFetcher.make_query({"symbol": "DGS10"}))
    assert key.startswith("mp:v2:fred:FredSeries:") and len(key.rsplit(":", 1)[-1]) == 32
    # 키(credential)는 쿼리 모델에 없으므로 캐시 키 재료가 될 수 없다 — 시그니처가 (provider, model, query) 뿐
    assert key == policy.key("fred", "FredSeries", FredSeriesFetcher.make_query({"symbol": "DGS10", "start_date": None}))


def test_not_allowed_provider_is_not_cached(fake_fred):
    ex = fred_executor(MemoryCache(), providers=())
    run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    res = run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    assert len(fake_fred) == 2 and "cache" not in res.extra


def test_refresh_skips_read_but_writes(fake_fred):
    ex = fred_executor(MemoryCache())
    run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    res = run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY, refresh=True))
    assert res.extra["cache"] == "miss" and len(fake_fred) == 2


def test_ttl_expiry(fake_fred):
    now = [0.0]
    ex = fred_executor(MemoryCache(clock=lambda: now[0]))
    run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    now[0] = fred_provider.cache_ttl + 1
    assert run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY)).extra["cache"] == "miss"


def test_empty_result_is_not_cached(fake_fred):
    ex = fred_executor(MemoryCache())
    for _ in range(2):
        with pytest.raises(Exception):
            run(ex.execute("fred", "FredSeries", {"symbol": "NOTHING"}, KEY))
    assert len(fake_fred) == 2


def test_concurrent_misses_fetch_once(monkeypatch):
    import MarketPulsePlatform.core.common.http as http

    calls = []

    async def slow(url, **_):
        if url.endswith("/fred/series"):
            return {"seriess": [{}]}
        calls.append(url)
        await asyncio.sleep(0.05)
        return {"observations": [{"date": "2026-11-02", "value": "1"}]}

    monkeypatch.setattr(http, "amake_json_request", slow)
    ex = fred_executor(MemoryCache())

    async def burst():
        return await asyncio.gather(*[ex.execute("fred", "FredSeries", {"symbol": "X"}, KEY) for _ in range(5)])

    results = run(burst())
    assert len(calls) == 1
    assert sorted(r.extra["cache"] for r in results) == ["hit"] * 4 + ["miss"]


# ── 정책 ───────────────────────────────────────────────
class Q(QueryParams):
    pass


class Row(Data):
    pass


class PcFetcher(LocalFetcher[Q, list[Row]]):
    cache_ttl = 60

    @classmethod
    def extract_data(cls, query, credentials, **kw):
        return [{}]


class NoCacheFetcher(ComputeFetcher[Q, list[Row]]):
    cache_ttl = 0

    @classmethod
    def extract_data(cls, query, credentials, **kw):
        return [{}]


def test_policy_only_server_target_and_positive_ttl():
    policy = CachePolicy(providers=frozenset({"p"}))
    p = Provider(name="p", cache_ttl=100, fetcher_dict={"Pc": PcFetcher, "No": NoCacheFetcher})
    assert PcFetcher.target is Target.LOCAL and policy.ttl(p, PcFetcher) is None
    assert policy.ttl(p, NoCacheFetcher) is None        # fetcher 가 0 으로 끔
    assert policy.ttl(fred_provider, fred_provider.fetcher_dict["FredSeries"]) is None  # 허용 목록 밖


def test_local_results_are_not_cached():
    class Bridge:
        n = 0

        async def call(self, *a):
            Bridge.n += 1
            return [{}]

    reg = Registry()
    reg.add(Provider(name="p", cache_ttl=100, fetcher_dict={"Pc": PcFetcher}))
    ex = QueryExecutor(reg, cache=MemoryCache(), cache_policy=CachePolicy(providers=frozenset({"p"})),
                       extractors={Target.LOCAL: LocalExtractor(Bridge())})
    run(ex.execute("p", "Pc", {}, user_id="u"))
    run(ex.execute("p", "Pc", {}, user_id="u"))
    assert Bridge.n == 2


# ── 저장소 ─────────────────────────────────────────────
def test_redis_cache_roundtrip_and_lock():
    async def scenario():
        cache = RedisCache(fakeredis.FakeAsyncRedis(), wait_timeout=0.1)
        await cache.set("k", {"a": [1, "가"]}, ttl=10)
        assert await cache.get("k") == {"a": [1, "가"]}
        assert await cache.get("none") is None
        async with cache.lock("k") as first:
            async with cache.lock("k") as second:   # 잡혀 있으면 기다리다 잠금 없이 진행
                assert (first, second) == (True, False)
        async with cache.lock("k") as again:        # 풀렸다
            assert again is True

    run(scenario())


def test_redis_outage_falls_back_to_source(fake_fred):
    class DeadRedis:
        async def get(self, *a, **k):
            raise ConnectionError("down")

        set = delete = get

    ex = fred_executor(RedisCache(DeadRedis()))
    res = run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    assert res.extra["cache"] == "miss" and len(fake_fred) == 1


def test_null_cache_never_hits(fake_fred):
    ex = fred_executor(NullCache())
    run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY))
    assert run(ex.execute("fred", "FredSeries", {"symbol": "DGS10"}, KEY)).extra["cache"] == "miss"


def test_ping_reports_cache_state():
    class DownRedis:
        async def ping(self):
            raise ConnectionError("down")

    assert run(NullCache().ping()) is None
    assert run(MemoryCache().ping()) is True
    assert run(RedisCache(fakeredis.FakeAsyncRedis()).ping()) is True
    assert run(RedisCache(DownRedis()).ping()) is False
