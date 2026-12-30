"""조회 — Fetcher 세 단계 · 실행기 · 레지스트리."""
import asyncio
from datetime import date

import pytest
from pydantic import Field

from MarketPulsePlatform.core import (
    ComputeFetcher, Data, EmptyDataError, Fetcher, MissingCredentialError, MpError, Provider, QueryExecutor,
    QueryParams, Registry, add_warning,
)
from MarketPulsePlatform.providers.models.fred import fred_provider


def run(coro):
    return asyncio.run(coro)


def fred_executor() -> QueryExecutor:
    reg = Registry()
    reg.add(fred_provider)
    return QueryExecutor(reg)


# ── FRED 샘플 ─────────────────────────────────────────────
def test_fred_series(fake_fred):
    res = run(fred_executor().execute("fred", "FredSeries", {"symbol": "DGS10", "start_date": "2026-11-01"}, {"fred_api_key": "k"}))
    assert res.provider == "fred"
    assert res.to_records() == [   # 세로형 — 값 없는 날('.')은 행이 없다
        {"date": date(2026, 11, 2), "symbol": "DGS10", "value": 4.10, "name": "DGS10 title", "unit": "Percent"},
    ]
    url = fake_fred[0]
    assert "series_id=DGS10" in url and "observation_start=2026-11-01" in url and "api_key=k" in url
    assert "aggregation_method" not in url and "units" not in url   # frequency · transform 이 없으면 보내지 않는다
    assert res.warnings[0].message == "DGS10: 값이 없는 날짜 1개"
    assert res.extra["metadata"]["DGS10"]["title"] == "DGS10 title"


def test_fred_many_series_in_request_order(fake_fred):
    res = run(fred_executor().execute("fred", "FredSeries", {"symbol": "DGS10,DGS2"}, {"fred_api_key": "k"}))
    assert [(r["date"], r["symbol"], r["value"]) for r in res.to_records()] == [
        (date(2026, 11, 2), "DGS10", 4.10),
        (date(2026, 11, 2), "DGS2", 3.60),
        (date(2026, 11, 3), "DGS2", 3.55),
    ]
    assert set(res.extra["metadata"]) == {"DGS10", "DGS2"} and len(fake_fred) == 2


def test_fred_frequency_transform_go_to_source_names(fake_fred):
    run(fred_executor().execute("fred", "FredSeries", {"symbol": "DGS10", "frequency": "m", "transform": "pc1", "aggregation_method": "avg"},
                                {"fred_api_key": "k"}))
    assert "frequency=m" in fake_fred[0] and "units=pc1" in fake_fred[0] and "aggregation_method=avg" in fake_fred[0]


def test_fred_transform_changes_unit(fake_fred):
    res = run(fred_executor().execute("fred", "FredSeries", {"symbol": "DGS10", "transform": "pc1"}, {"fred_api_key": "k"}))
    assert res.to_records()[0]["unit"] == "Percent Change from Year Ago"


def test_fred_series_info_failure_is_not_fatal(monkeypatch):
    import MarketPulsePlatform.core.common.http as http
    from MarketPulsePlatform.core import UpstreamError

    async def fake(url, *, params=None, **_):
        if url.endswith("/fred/series"):
            raise UpstreamError("계열 정보 실패")
        return {"observations": [{"date": "2026-11-02", "value": "1"}]}

    monkeypatch.setattr(http, "amake_json_request", fake)
    res = run(fred_executor().execute("fred", "FredSeries", {"symbol": "X"}, {"fred_api_key": "k"}))
    assert res.to_records() == [{"date": date(2026, 11, 2), "symbol": "X", "value": 1.0, "name": None, "unit": None}]
    assert res.extra["metadata"]["X"]["title"] is None


def test_missing_key_is_424(fake_fred):
    with pytest.raises(MissingCredentialError) as exc:
        run(fred_executor().execute("fred", "FredSeries", {"symbol": "DGS10"}, {}))
    assert exc.value.status_code == 424


def test_other_provider_keys_are_dropped():
    assert fred_executor().filter_credentials("fred", {"fred_api_key": "a", "fmp_api_key": "b"}) == {"fred_api_key": "a"}


def test_unknown_param_is_422():
    with pytest.raises(MpError) as exc:
        run(fred_executor().execute("fred", "FredSeries", {"symbol": "X", "nope": 1}, {"fred_api_key": "k"}))
    assert exc.value.status_code == 422


def test_empty_result_is_404(fake_fred):
    with pytest.raises(EmptyDataError):
        run(fred_executor().execute("fred", "FredSeries", {"symbol": "NOTHING"}, {"fred_api_key": "k"}))


# ── 베이스 동작 ────────────────────────────────────────────
class CountQuery(QueryParams):
    n: int = Field(default=3)


class CountRow(Data):
    __alias_dict__ = {"i": "num"}
    i: int


class CountFetcher(ComputeFetcher[CountQuery, list[CountRow]]):
    @classmethod
    def extract_data(cls, query, credentials, **kwargs):
        add_warning("동기 fetcher 경고")
        return [{"num": i} for i in range(query.n)]


class BoomFetcher(ComputeFetcher[CountQuery, list[CountRow]]):
    @classmethod
    async def aextract_data(cls, query, credentials, **kwargs):
        raise RuntimeError("소스가 죽었다")


def demo_executor() -> QueryExecutor:
    reg = Registry()
    reg.add(Provider(name="demo", fetcher_dict={"Count": CountFetcher, "Boom": BoomFetcher}))
    return QueryExecutor(reg)


def test_sync_fetcher_aliases_and_warnings():
    res = run(demo_executor().execute("demo", "Count", {"n": 2}))
    assert res.to_records() == [{"i": 0}, {"i": 1}]
    assert res.warnings[0].message == "동기 fetcher 경고"


def test_source_exception_is_502():
    with pytest.raises(MpError) as exc:
        run(demo_executor().execute("demo", "Boom", {}))
    assert exc.value.status_code == 502


def test_fetcher_checked_at_class_definition():
    with pytest.raises(TypeError):
        class NoExtract(Fetcher[CountQuery, list[CountRow]]):  # noqa: F841
            pass


def test_registry_errors():
    reg = Registry()
    reg.add(Provider(name="demo"))
    with pytest.raises(MpError):
        reg.add(Provider(name="demo"))
    with pytest.raises(MpError) as exc:
        reg.fetcher("demo", "Nope")
    assert exc.value.status_code == 404


def test_registry_from_targets():
    reg = Registry.from_targets(["MarketPulsePlatform.providers.models.fred:fred_provider"])
    assert [p.name for p in reg.providers()] == ["fred"]
    assert reg.all_credential_keys() == ["fred_api_key"]


def test_registry_from_package_finds_every_provider_folder():
    reg = Registry.from_package()
    assert [p.name for p in reg.providers()] == ["alphavantage", "altdata", "bls", "cftc", "dart", "db", "defillama", "ecos", "eia", "epoch", "finmind", "finra", "fmp", "fred", "kalshi", "kis", "kosis", "krx", "marketpulse", "nasdaq", "nasdaqtrader", "nyfed", "oecd", "ofr", "polygon", "portwatch", "quantlib", "sec", "social", "tiingo", "treasury", "wsj", "yahoo"]


def test_registry_from_package_rejects_bad_folders(tmp_path, monkeypatch):
    import sys
    import textwrap

    def make(pkg: str, folders: dict[str, str]) -> str:
        root = tmp_path / pkg
        root.mkdir()
        (root / "__init__.py").write_text("", encoding="utf-8")
        for name, body in folders.items():
            (root / name).mkdir()
            (root / name / "__init__.py").write_text(textwrap.dedent(body), encoding="utf-8")
        return pkg

    monkeypatch.syspath_prepend(str(tmp_path))
    ok = make("pkg_ok", {"alpha": "from MarketPulsePlatform.core import Provider\nalpha_provider = Provider(name='alpha')\n",
                         "_private": "", "utils_not_pkg": "from MarketPulsePlatform.core import Provider\nx = Provider(name='utils_not_pkg')\n"})
    assert [p.name for p in Registry.from_package(ok).providers()] == ["alpha", "utils_not_pkg"]   # _ 로 시작하는 폴더는 건너뛴다
    with pytest.raises(MpError, match="폴더 이름"):
        Registry.from_package(make("pkg_name", {"beta": "from MarketPulsePlatform.core import Provider\np = Provider(name='other')\n"}))
    with pytest.raises(MpError, match="하나여야"):
        Registry.from_package(make("pkg_none", {"gamma": "x = 1\n"}))
    for name in [m for m in sys.modules if m.startswith(("pkg_ok", "pkg_name", "pkg_none"))]:
        del sys.modules[name]
