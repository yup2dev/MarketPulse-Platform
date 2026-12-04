"""파이프라인 — 쿼리 → 받아 오기(target) → 계산 → 행, 단계별 오류 코드."""
import asyncio
from typing import Any

import pytest
from pydantic import Field

from MarketPulsePlatform.core import (
    ComputeFetcher, Data, DbFetcher, FetcherOfflineError, LocalFetcher, MpError, Provider, QueryExecutor, QueryParams,
    Registry, Target,
)
from MarketPulsePlatform.core.query import DbExtractor, LocalExtractor


def run(coro):
    return asyncio.run(coro)


class NumQuery(QueryParams):
    n: int = Field(default=3)


class NumRow(Data):
    i: int
    double: int | None = None


STEPS: list[str] = []


class DoubleFetcher(ComputeFetcher[NumQuery, list[NumRow]]):
    """받아 오기에서 가공까지 → transform_data 는 검증만."""

    @classmethod
    def extract_data(cls, query, credentials, **kw):
        STEPS.append("extract")
        return [{"i": i, "double": i * 2} for i in range(query.n)]

    @classmethod
    def transform_data(cls, query, data, **kw):
        STEPS.append("transform_data")
        return [NumRow.model_validate(d) for d in data]


class BrokenRows(ComputeFetcher[NumQuery, list[NumRow]]):
    """받아 오기가 모델과 맞지 않는 행을 낸다."""

    @classmethod
    def extract_data(cls, query, credentials, **kw):
        return [{"i": "하나"}]


class PcFetcher(LocalFetcher[NumQuery, list[NumRow]]):
    @classmethod
    def extract_data(cls, query, credentials, **kw):  # exe 에서만 돈다 — 서버 테스트에서는 불리면 안 된다
        raise AssertionError("서버에서 local extract 를 부르면 안 된다")


class TableFetcher(DbFetcher[NumQuery, list[NumRow]]):
    @classmethod
    def extract_data(cls, query, credentials, *, db=None, **kw):
        return [{"i": v} for v in db["rows"][: query.n]]


def executor(**kw: Any) -> QueryExecutor:
    reg = Registry()
    reg.add(Provider(name="demo", fetcher_dict={
        "Double": DoubleFetcher, "Broken": BrokenRows, "Pc": PcFetcher, "Table": TableFetcher,
    }))
    return QueryExecutor(reg, **kw)


def test_target_is_declared_on_base():
    assert DoubleFetcher.target is Target.SERVER
    assert PcFetcher.target is Target.LOCAL
    assert TableFetcher.target is Target.DB


def test_bad_target_fails_at_class_definition():
    with pytest.raises(ValueError):
        class Wrong(ComputeFetcher[NumQuery, list[NumRow]]):  # noqa: F841
            target = "cloud"

            @classmethod
            def extract_data(cls, query, credentials, **kw):
                return []


def test_extract_then_transform_data():
    STEPS.clear()
    res = run(executor().execute("demo", "Double", {"n": 2}))
    assert STEPS == ["extract", "transform_data"]
    assert res.to_records() == [{"i": 0, "double": 0}, {"i": 1, "double": 2}]


def test_rows_not_matching_model_are_500_processing_error():
    with pytest.raises(MpError) as exc:
        run(executor().execute("demo", "Broken", {}))
    assert (exc.value.status_code, exc.value.code) == (500, "processing_error")


def test_invalid_params_is_422():
    with pytest.raises(MpError) as exc:
        run(executor().execute("demo", "Double", {"n": "many"}))
    assert (exc.value.status_code, exc.value.code) == (422, "invalid_params")


# ── local ──────────────────────────────────────────────
class FakeBridge:
    def __init__(self):
        self.calls = []

    async def call(self, user_id, provider, model, query):
        self.calls.append((user_id, provider, model, query))
        return [{"i": 5}]


def test_local_without_bridge_is_503_fetcher_offline():
    with pytest.raises(FetcherOfflineError) as exc:
        run(executor().execute("demo", "Pc", {}, user_id="u1"))
    assert (exc.value.status_code, exc.value.code) == (503, "fetcher_offline")


def test_local_needs_user():
    bridge = FakeBridge()
    with pytest.raises(FetcherOfflineError):
        run(executor(extractors={Target.LOCAL: LocalExtractor(bridge)}).execute("demo", "Pc", {}))
    assert bridge.calls == []


def test_local_goes_through_bridge_and_validates_on_server():
    bridge = FakeBridge()
    ex = executor(extractors={Target.LOCAL: LocalExtractor(bridge)})
    res = run(ex.execute("demo", "Pc", {"n": 7}, {"demo_api_key": "secret"}, user_id="u1"))
    assert res.to_records() == [{"i": 5, "double": None}]         # exe 가 준 행을 서버가 검증
    assert bridge.calls == [("u1", "demo", "Pc", {"n": 7})]       # 정규화된 쿼리만, 키는 보내지 않는다


# ── db ─────────────────────────────────────────────────
def test_db_without_session_is_503():
    with pytest.raises(MpError) as exc:
        run(executor().execute("demo", "Table", {}))
    assert (exc.value.status_code, exc.value.code) == (503, "db_unavailable")


def test_db_gets_session_from_factory_and_closes_it():
    import threading
    from contextlib import contextmanager

    events = []

    @contextmanager
    def session():
        events.append(("open", threading.get_ident()))
        yield {"rows": [10, 20, 30]}
        events.append(("close", threading.get_ident()))

    res = run(executor(extractors={Target.DB: DbExtractor(session)}).execute("demo", "Table", {"n": 2}))
    assert [r["i"] for r in res.to_records()] == [10, 20]
    assert [e[0] for e in events] == ["open", "close"]
    assert events[0][1] == events[1][1] != threading.get_ident()   # 워커 스레드 하나에서 열고 닫는다


def test_db_fetcher_must_be_sync():
    with pytest.raises(TypeError, match="동기"):
        class AsyncTable(DbFetcher[NumQuery, list[NumRow]]):  # noqa: F841
            @classmethod
            async def aextract_data(cls, query, credentials, **kw):
                return []


def test_meta_result_goes_to_extra_metadata():
    from MarketPulsePlatform.core import MetaResult

    class WithMeta(ComputeFetcher[NumQuery, list[NumRow]]):
        @classmethod
        def extract_data(cls, query, credentials, **kw):
            return [{"i": 1}]

        @classmethod
        def transform_data(cls, query, data, **kw):
            return MetaResult(result=[NumRow(**d) for d in data], metadata={"table": "T1"})

    reg = Registry()
    reg.add(Provider(name="m", fetcher_dict={"W": WithMeta}))
    res = run(QueryExecutor(reg).execute("m", "W", {}))
    assert res.to_records() == [{"i": 1, "double": None}] and res.extra["metadata"] == {"table": "T1"}
