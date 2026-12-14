"""KIS — 시세 · 차트 · 위험 지표 · 잔고 · 주문 미리보기 (모두 exe) · 주문 보내기 차단 · 기술 지표 · exe 키 저장소.

HTTP 는 가짜로 (네트워크 없음).
"""
import asyncio
import json
import math
from datetime import date, timedelta

import pytest

import MarketPulsePlatform.core.common.http as http
import MarketPulsePlatform.providers.models.kis.utils.helpers as kis
from MarketPulsePlatform.core import (
    EmptyDataError, InvalidParamsError, MissingCredentialError, RateLimitError, UnauthorizedError, UpstreamError,
)
from MarketPulsePlatform.core.common import risk
from MarketPulsePlatform.providers.models.kis import kis_provider
from MarketPulsePlatform.providers.models.kis.account_balance import KisAccountBalanceFetcher
from MarketPulsePlatform.providers.models.kis.order_preview import KisOrderPreviewFetcher
from MarketPulsePlatform.providers.process_models.stock.technical_signals import TechnicalSignalsData
from MarketPulsePlatform.worker import local_api, runner
from MarketPulsePlatform.worker.keys import KeyStore
from MarketPulsePlatform.worker.link import Link
from MarketPulsePlatform.worker.state import State

CREDS = {"kis_appkey": "APPKEY123456", "kis_appsecret": "SECRET", "kis_account": "12345678-01"}


def run(coro):
    return asyncio.run(coro)


def execute(model, params, credentials=CREDS):
    """exe 가 하는 대로 — 이 프로세스에서 transform_query → extract → transform_data. 행 dict 목록."""
    rows = run(kis_provider.fetcher_dict[model].fetch_data(params, credentials))
    return [r.model_dump() for r in rows]


@pytest.fixture
def fake(monkeypatch):
    """KIS 가짜 — routes: {경로 끝: 함수(kw) → 응답}. 토큰 요청은 알아서 답한다."""
    kis._tokens.clear()
    calls: list[tuple[str, dict]] = []
    routes: dict = {}

    async def handler(url, **kw):
        calls.append((url, kw))
        if url.endswith("/oauth2/tokenP"):
            return {"access_token": "TOKEN", "expires_in": 86400}
        for tail, fn in routes.items():
            if url.endswith(tail):
                return fn(kw)
        raise AssertionError(f"모르는 경로 {url}")

    monkeypatch.setattr(http, "amake_json_request", handler)
    return routes, calls


# ── 순수 함수 ───────────────────────────────────────────────
def test_codes_and_accounts():
    assert kis.split_codes("005930, A000660,069500.KS,005930") == ["005930", "000660", "069500"]
    with pytest.raises(InvalidParamsError):
        kis.split_codes("AAPL")
    assert kis.split_account("12345678-01") == ("12345678", "01") == kis.split_account("1234567801")
    with pytest.raises(InvalidParamsError):
        kis.split_account("1234-5")
    assert kis.mask_account("12345678-01") == "1234****-01"


@pytest.mark.parametrize("body, error", [
    ({"rt_cd": "1", "msg_cd": "EGW00123", "msg1": "기간이 만료된 token"}, UnauthorizedError),
    ({"rt_cd": "1", "msg_cd": "EGW00201", "msg1": "초당 거래건수 초과"}, RateLimitError),
    ({"rt_cd": "7", "msg_cd": "APBK0013", "msg1": "조회할 자료가 없습니다"}, UpstreamError),
])
def test_check_response_errors(body, error):
    with pytest.raises(error):
        kis.check_response(body)
    assert kis.check_response({"rt_cd": "0", "output": []}) == {"rt_cd": "0", "output": []}


def test_risk_metrics_beta_and_drawdown():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(6)]
    bench_r = [0.01, -0.02, 0.015, 0.005, -0.01]
    bench, stock = {days[0]: 100.0}, {days[0]: 50.0}
    for d0, d1, r in zip(days, days[1:], bench_r):
        bench[d1] = bench[d0] * (1 + r)
        stock[d1] = stock[d0] * (1 + 2 * r)      # 늘 벤치마크의 두 배로 움직인다
    m = risk.risk_metrics(stock, bench)
    assert m["beta"] == pytest.approx(2.0) and m["correlation"] == pytest.approx(1.0)
    assert m["observations"] == 5 and m["max_drawdown"] == pytest.approx(-4.0)   # 고점(+2%) 뒤 -4%
    assert m["annual_volatility"] == pytest.approx(risk.stdev([2 * r for r in bench_r]) * math.sqrt(252) * 100, rel=1e-4)
    assert risk.max_drawdown([100, 120, 90, 130, 65]) == pytest.approx(-50.0)


def test_technical_indicators():
    assert risk.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert risk.ema([1, 2, 3], 2) == [None, 1.5, pytest.approx(2.5)]
    up = risk.rsi([float(i) for i in range(20)], 14)
    assert up[13] is None and up[14] == 100.0                   # 오르기만 하면 100
    line, sig, hist = risk.macd([float(i) for i in range(40)])
    assert line[24] is None and line[25] == pytest.approx(7.0) and sig[33] is not None
    hi, lo = risk.bollinger([2.0] * 20, 20)
    assert hi[19] == lo[19] == 2.0


# ── exe: 현재가 · 차트 · 위험 지표 ───────────────────────────
def test_quote(fake):
    routes, calls = fake
    routes["/inquire-price"] = lambda kw: {"rt_cd": "0", "output": {
        "stck_prpr": "70000", "prdy_vrss": "1500", "prdy_vrss_sign": "5", "prdy_ctrt": "2.10", "acml_vol": "123",
        "hts_avls": "4178000", "per": "13.5", "pbr": "1.2", "w52_hgpr": "88000", "bstp_kor_isnm": "전기전자"}}
    rows = execute("EquityQuote", {"symbol": "005930,000660"})
    assert [r["symbol"] for r in rows] == ["005930", "000660"]
    assert rows[0]["change"] == -1500 and rows[0]["change_percent"] == -2.1 and rows[0]["market_cap"] == 4178000 * 1e8
    assert rows[0]["pe_ratio"] == 13.5 and rows[0]["sector"] == "전기전자"
    price_calls = [kw for url, kw in calls if url.endswith("/inquire-price")]
    assert price_calls[0]["headers"]["tr_id"] == "FHKST01010100" and price_calls[0]["params"]["fid_input_iscd"] == "005930"
    with pytest.raises(MissingCredentialError):
        execute("EquityQuote", {"symbol": "005930"}, {})


def _bars(start: date, n: int, close0: float = 100.0, step: float = 1.0) -> list[dict]:
    return [{"stck_bsop_date": (start + timedelta(days=i)).strftime("%Y%m%d"), "stck_oprc": "1", "stck_hgpr": "2",
             "stck_lwpr": "0.5", "stck_clpr": str(close0 + i * step), "acml_vol": "10"} for i in range(n)]


def test_historical_pages_back_and_returns_oldest_first(fake):
    routes, calls = fake
    start = date(2025, 1, 1)
    all_bars = _bars(start, 150)

    def chart(kw):
        p = kw["params"]
        assert p["fid_period_div_code"] == "D" and p["fid_org_adj_prc"] == "0"
        end = p["fid_input_date_2"]
        page = [b for b in all_bars if b["stck_bsop_date"] <= end][::-1][:100]   # 최신부터 100개
        return {"rt_cd": "0", "output1": {"hts_kor_isnm": "삼성전자"}, "output2": page}

    routes["/inquire-daily-itemchartprice"] = chart
    rows = execute("EquityHistorical", {"symbol": "005930", "start_date": "2025-01-01", "end_date": "2025-12-31"})
    assert len(rows) == 150 and rows[0]["date"] == start and rows[-1]["close"] == 249.0
    assert sum(url.endswith("itemchartprice") for url, _ in calls) == 2


def test_historical_empty_is_404(fake):
    routes, _ = fake
    routes["/inquire-daily-itemchartprice"] = lambda kw: {"rt_cd": "0", "output1": {}, "output2": [{}]}
    with pytest.raises(EmptyDataError):
        execute("EquityHistorical", {"symbol": "005930"})


def test_stock_risk_against_kospi(fake):
    routes, _ = fake
    start = date(2026, 1, 1)
    idx = [{"stck_bsop_date": b["stck_bsop_date"], "bstp_nmix_prpr": b["stck_clpr"]} for b in _bars(start, 30, 2000, 5)]
    routes["/inquire-daily-indexchartprice"] = lambda kw: (
        {"rt_cd": "0", "output2": idx[::-1]} if kw["params"]["fid_input_iscd"] == "0001" else pytest.fail("kospi 가 아니다"))
    routes["/inquire-daily-itemchartprice"] = lambda kw: {"rt_cd": "0", "output1": {"hts_kor_isnm": "테스트"},
                                                          "output2": _bars(start, 30, 100, 1)[::-1]}
    rows = execute("StockRisk", {"symbol": "005930", "start_date": "2026-01-01", "end_date": "2026-01-30"})
    r = rows[0]
    assert r["name"] == "테스트" and r["benchmark"] == "KOSPI" and r["observations"] == 29
    assert r["period_return"] == pytest.approx(29.0) and r["max_drawdown"] == 0.0
    assert r["beta"] is not None and r["correlation"] == pytest.approx(1.0, abs=0.05)
    with pytest.raises(Exception):
        execute("StockRisk", {"symbol": ",".join(f"{i:06d}" for i in range(21))})


def test_technical_signals_on_kis_history(fake):
    routes, _ = fake
    start = date(2026, 1, 1)
    routes["/inquire-daily-itemchartprice"] = lambda kw: {"rt_cd": "0", "output2": _bars(start, 70)[::-1]}
    bars = run(kis_provider.fetcher_dict["EquityHistorical"].fetch_data(
        {"symbol": "005930", "start_date": "2026-01-01", "end_date": "2026-03-31"}, CREDS))
    rows = [r.model_dump() for r in TechnicalSignalsData.apply(bars)]                # 가공은 서버에서 (원본은 exe)
    newest_first = [r.model_dump() for r in TechnicalSignalsData.apply(bars[::-1])][::-1]
    assert [r["sma20"] for r in newest_first] == [r["sma20"] for r in rows]          # 원본 순서와 무관
    assert rows[18]["sma20"] is None and rows[19]["sma20"] == pytest.approx(109.5)
    assert rows[59]["sma60"] == pytest.approx(129.5) and rows[-1]["rsi14"] == 100.0
    assert rows[1]["return_1d"] == pytest.approx(1.0)


# ── exe: 잔고 · 주문 미리보기 · 주문 차단 ────────────────────────
def _exe(fetcher, params, credentials=CREDS):
    return run(fetcher.fetch_data(params, credentials))


def test_account_balance_pages_weights_and_summary(fake):
    routes, calls = fake

    def bal(kw):
        p = kw["params"]
        assert (p["CANO"], p["ACNT_PRDT_CD"]) == ("12345678", "01") and kw["headers"]["tr_id"] == "TTTC8434R"
        if not p["CTX_AREA_NK100"]:
            return {"rt_cd": "0", "ctx_area_fk100": "F", "ctx_area_nk100": "N1", "output1": [
                {"pdno": "005930", "prdt_name": "삼성전자", "hldg_qty": "10", "pchs_avg_pric": "60000", "prpr": "70000",
                 "evlu_amt": "700000", "evlu_pfls_amt": "100000", "evlu_pfls_rt": "16.67", "pchs_amt": "600000"},
                {"pdno": "035720", "prdt_name": "카카오", "hldg_qty": "0", "evlu_amt": "0"}],
                "output2": [{"dnca_tot_amt": "50000", "tot_evlu_amt": "1050000"}]}
        assert kw["headers"]["tr_cont"] == "N"
        return {"rt_cd": "0", "ctx_area_fk100": "F", "ctx_area_nk100": "N1", "output1": [
            {"pdno": "000660", "prdt_name": "SK하이닉스", "hldg_qty": "1", "evlu_amt": "300000", "pchs_amt": "250000"}],
            "output2": [{"dnca_tot_amt": "50000", "tot_evlu_amt": "1050000"}]}

    routes["/inquire-balance"] = bal
    res = _exe(KisAccountBalanceFetcher, {})
    rows = [r.model_dump() for r in res.result]
    assert [r["symbol"] for r in rows] == ["005930", "000660"]               # 수량 0 은 빠지고 평가금액 순
    assert rows[0]["weight"] == pytest.approx(70.0) and rows[1]["weight"] == pytest.approx(30.0)
    assert res.metadata["cash"] == 50000 and res.metadata["total_value"] == 1050000 and res.metadata["holdings"] == 2
    assert sum(url.endswith("inquire-balance") for url, _ in calls) == 2       # 같은 연속 키가 오면 멈춘다
    json.dumps(res.metadata)
    with pytest.raises(MissingCredentialError) as exc:
        _exe(KisAccountBalanceFetcher, {}, {"kis_appkey": "A", "kis_appsecret": "S"})
    assert exc.value.detail["missing"] == ["kis_account"]


def test_paper_account_uses_paper_host_and_tr(fake):
    routes, calls = fake
    routes["/inquire-balance"] = lambda kw: {"rt_cd": "0", "output1": [], "output2": [{}]}
    _exe(KisAccountBalanceFetcher, {}, {**CREDS, "kis_env": "paper"})
    url, kw = [c for c in calls if c[0].endswith("inquire-balance")][0]
    assert url.startswith(kis.REST_URL["paper"]) and kw["headers"]["tr_id"] == "VTTC8434R"


def test_order_preview_never_sends(fake):
    routes, calls = fake
    rows = _exe(KisOrderPreviewFetcher, {"symbol": "005930", "side": "buy", "quantity": 3, "price": 70000})
    r = rows[0].model_dump()
    assert r["status"] == "disabled" and r["estimated_amount"] == 210000 and r["tr_id"] == "TTTC0012U"
    assert r["account"] == "1234****-01" and r["request_body"]["CANO"] == "1234****" and "12345678" not in json.dumps(r)
    assert calls == []                                                          # 지정가는 네트워크를 쓰지 않는다
    routes["/inquire-price"] = lambda kw: {"rt_cd": "0", "output": {"stck_prpr": "71000"}}
    r = _exe(KisOrderPreviewFetcher, {"symbol": "005930", "side": "sell", "quantity": 2, "order_type": "market"})[0]
    assert r.price == 71000 and r.tr_id == "TTTC0011U" and r.request_body["ORD_UNPR"] == "0"
    assert not any("order-cash" in url for url, _ in calls)
    with pytest.raises(InvalidParamsError):
        _exe(KisOrderPreviewFetcher, {"symbol": "005930", "side": "buy", "quantity": 1})   # 지정가인데 가격 없음


def test_orders_are_switched_off(fake):
    _, calls = fake
    assert kis.ORDERS_ENABLED is False
    order = kis.build_order("12345678-01", "005930", "buy", 1, "limit", 70000)
    with pytest.raises(kis.OrdersDisabledError) as exc:
        run(kis.place_order(order, "A", "S"))
    assert exc.value.status_code == 403 and calls == []                       # 토큰도 받지 않는다


def test_order_and_account_models_run_only_on_the_pc():
    targets = {m: str(f.target) for m, f in kis_provider.fetcher_dict.items()}
    # 운영 서버에는 KIS 키를 두지 않는다 — 키가 필요한 새 모델은 전부 사용자 PC 에서
    assert {targets[m] for m in ("EquityQuote", "EquityHistorical", "StockRisk", "AccountBalance", "OrderPreview")} == {"local"}
    assert "account" not in kis_provider.credentials                           # 서버는 계좌번호 키를 찾지도 않는다


# ── exe 키 저장소 ─────────────────────────────────────────────
def test_key_store_roundtrip_mask_and_env(tmp_path):
    store = KeyStore(tmp_path / "keys.dat", environ={"KIS_ENV": "paper", "FRED_API_KEY": "x"})
    store.set("kis", {"appkey": "PSabcdefghij", "appsecret": "secret-secret", "account": "12345678-01"})
    assert b"PSabcdefghij" not in (tmp_path / "keys.dat").read_bytes() or not hasattr(__import__("ctypes"), "windll")
    assert store.credentials("kis") == {"kis_env": "paper", "kis_appkey": "PSabcdefghij", "kis_appsecret": "secret-secret",
                                        "kis_account": "12345678-01"}
    assert store.status()["kis"] == {"appkey": "PSab…", "appsecret": "secr…", "account": "1234****-01", "env": "paper"}
    store.set("kis", {"appsecret": ""})
    assert "kis_appsecret" not in store.credentials("kis")
    with pytest.raises(ValueError):
        store.set("kis", {"password": "x"})
    store.clear("kis")
    assert store.credentials("kis") == {"kis_env": "paper"}


def test_runner_passes_only_that_providers_local_keys(tmp_path):
    seen = {}

    class Fake(KisAccountBalanceFetcher):
        @staticmethod
        async def aextract_data(query, credentials, **kw):
            seen.update(credentials or {})
            return {"rows": [], "metadata": {}}

    store = KeyStore(tmp_path / "keys.dat", environ={"FRED_API_KEY": "nope"})
    store.set("kis", {"appkey": "A", "appsecret": "S", "account": "1234567801"})
    out = run(runner.run({"kis/AccountBalance": Fake}, {"id": "1", "provider": "kis", "model": "AccountBalance", "query": {}}, store))
    assert out["type"] == "result" and seen == {"kis_appkey": "A", "kis_appsecret": "S", "kis_account": "1234567801"}


def test_local_keys_endpoint(tmp_path):
    from aiohttp.test_utils import TestClient as AioClient, TestServer

    async def main():
        link = Link(State(), tmp_path / "state.json", {}, KeyStore(tmp_path / "keys.dat", environ={}))
        async with AioClient(TestServer(local_api.make_app(link, lambda: None))) as c:
            h = {"Origin": "https://finance.dns-co.kr"}
            assert (await c.get("/keys", headers={"Origin": "https://evil.example"})).status == 403
            r = await c.put("/keys", json={"provider": "kis", "values": {"appkey": "PSabcdefghij", "account": "1234567801"}}, headers=h)
            body = await r.json()
            assert r.status == 200 and body["keys"]["kis"]["appkey"] == "PSab…" and "PSabcdefghij" not in json.dumps(body)
            assert (await c.put("/keys", json={"provider": "kis", "values": {"nope": "x"}}, headers=h)).status == 422
            assert (await c.put("/keys", json={"provider": "evil", "values": {}}, headers=h)).status == 422
            r = await c.get("/keys", headers=h)
            assert (await r.json())["fields"]["kis"] == ["appkey", "appsecret", "account", "env"]
            r = await c.delete("/keys", json={"provider": "kis"}, headers=h)
            assert (await r.json())["keys"]["kis"]["appkey"] is None

    run(main())
