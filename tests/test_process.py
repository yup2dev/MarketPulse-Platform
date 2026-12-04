"""가공용 Data — 원본 행에서 칸마다 함수로. provider 는 받아 오기만, 가공은 서버에서."""
import asyncio
from datetime import date
from typing import Optional

import pytest

from MarketPulsePlatform.core import Data, MpError, ProcessData, QueryExecutor, Registry, Target
from MarketPulsePlatform.core.query import LocalExtractor
from MarketPulsePlatform.providers.models.yahoo import yahoo_provider
from MarketPulsePlatform.providers.process_models.stock.price_performance import PricePerformanceData
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData



# ── 칸 = 함수 ───────────────────────────────────────────
class Src(Data):
    a: int
    b: Optional[int] = None


def total(row):
    return row.a + (row.b or 0)


def diff(row, prev):
    return row.a - prev.a if prev else None


def position(i, rows, first, query):
    return f"{i + 1}/{len(rows)} from {first.a} q={query}"


class Out(ProcessData):
    __source__ = Src
    __calc_dict__ = {"total": total, "diff": diff, "where": position}

    a: int                        # 원본 칸 그대로
    total: int
    diff: Optional[int] = None
    where: str


def test_apply_copies_source_fields_and_calls_functions_by_argument_name():
    rows = [Src(a=1, b=2), Src(a=5)]
    out = Out.apply(rows, query="Q")
    assert [o.model_dump() for o in out] == [
        {"a": 1, "total": 3, "diff": None, "where": "1/2 from 1 q=Q"},
        {"a": 5, "total": 5, "diff": 4, "where": "2/2 from 1 q=Q"},
    ]


def test_definition_errors():
    with pytest.raises(TypeError, match="없는 칸"):
        class BadCalc(ProcessData):  # noqa: F841
            __source__ = Src
            __calc_dict__ = {"nope": total}
            a: int

    with pytest.raises(TypeError, match="Src 에 없는 칸"):
        class Unmapped(ProcessData):  # noqa: F841
            __source__ = Src
            c: int                                  # 원본에도 없고 함수도 없다

    with pytest.raises(TypeError, match="모르는 인자"):
        def weird(row, today):
            return 1

        class BadArgs(ProcessData):  # noqa: F841
            __source__ = Src
            __calc_dict__ = {"x": weird}
            x: int


# ── 실행기 · 경로 ───────────────────────────────────────
class Bridge:
    """사용자 PC(exe) 흉내 — 가격 이력 원본만 준다 (가공 없음)."""

    async def call(self, user_id, provider, model, query):
        return [
            {"date": "2026-11-02", "high": 101.0, "low": 99.0, "close": 100.0},
            {"date": "2026-11-03", "high": 112.0, "low": 100.0, "close": 110.0},
        ]


def executor():
    reg = Registry()
    reg.add(yahoo_provider)
    return QueryExecutor(reg, extractors={Target.LOCAL: LocalExtractor(Bridge())})


def test_local_source_is_processed_on_server():
    res = asyncio.run(executor().execute_process(PricePerformanceData, "yahoo", "EquityHistorical", {"symbol": "AAPL"}, user_id="u1"))
    assert res.to_records() == [
        {"date": date(2026, 11, 2), "close": 100.0, "cumulative_return": 0.0, "intraday_range": 2.0202},
        {"date": date(2026, 11, 3), "close": 110.0, "cumulative_return": 10.0, "intraday_range": 12.0},
    ]
    assert res.extra["process"] == "PricePerformanceData" and res.extra["model"] == "EquityHistorical"


def test_function_error_is_500():
    def boom(row):
        raise ZeroDivisionError

    class Broken(ProcessData):
        __source__ = EquityHistoricalData
        __calc_dict__ = {"close": boom}
        date: date
        close: Optional[float] = None

    with pytest.raises(MpError) as exc:
        asyncio.run(executor().execute_process(Broken, "yahoo", "EquityHistorical", {"symbol": "AAPL"}, user_id="u1"))
    assert (exc.value.status_code, exc.value.code) == (500, "processing_error")


def test_registry_finds_process_and_its_source_model():
    reg = Registry.from_package()
    assert reg.processes()["PricePerformance"] is PricePerformanceData        # 이름 = 클래스 이름 - Data (등록 코드 없음)
    assert reg.process_source("yahoo", "PricePerformance") == (PricePerformanceData, "EquityHistorical")
    with pytest.raises(MpError):
        reg.process_source("fred", "PricePerformance")                         # 원본을 주지 않는 provider


def test_app_has_process_route(client, monkeypatch):
    from MarketPulsePlatform.app import deps

    op = client.app.openapi()["paths"]["/api/data/yahoo/PricePerformance"]["get"]
    assert {"symbol", "start_date", "interval"} <= {p["name"] for p in op["parameters"]}   # 원본 모델의 파라미터
    params = {"symbol": "AAPL"}
    # 호출 허용 열쇠는 경로 그대로 (yahoo, PricePerformance) — 위젯에 없으면 local(exe) 원본은 막힌다
    deps.reset()
    r = client.get("/api/data/yahoo/PricePerformance", params=params)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "api_not_registered"
    monkeypatch.setenv("WIDGET_GATE_LOCAL", "off")
    deps.reset()
    r = client.get("/api/data/yahoo/PricePerformance", params=params)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "fetcher_offline"   # exe 가 없으니 원본부터 못 받는다
