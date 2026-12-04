"""국내 provider — ECOS · KOSIS · KRX · KIS · QuantLib. HTTP 는 가짜로 (네트워크 없음)."""
import asyncio
from datetime import date

import pytest

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core import EmptyDataError, MissingCredentialError, MpError, QueryExecutor, Registry, UnauthorizedError
from MarketPulsePlatform.providers.models.ecos import ecos_provider
from MarketPulsePlatform.providers.models.kis import kis_provider
from MarketPulsePlatform.providers.models.kosis import kosis_provider
from MarketPulsePlatform.providers.models.krx import krx_provider
from MarketPulsePlatform.providers.models.quantlib import quantlib_provider


def run(coro):
    return asyncio.run(coro)


def execute(provider, model, params, credentials=None):
    reg = Registry()
    reg.add(provider)
    return run(QueryExecutor(reg).execute(provider.name, model, params, credentials))


def fake_http(monkeypatch, handler):
    calls = []

    async def fake(url, **kw):
        calls.append((url, kw))
        return handler(url, kw)

    monkeypatch.setattr(http, "amake_json_request", fake)
    return calls


# ── ECOS ───────────────────────────────────────────────
def test_ecos_series(monkeypatch):
    calls = fake_http(monkeypatch, lambda url, kw: {"StatisticSearch": {"row": [
        {"TIME": "202401", "DATA_VALUE": "1,234.5", "ITEM_NAME1": "기준금리", "UNIT_NAME": "%", "STAT_NAME": "한국은행 기준금리"},
        {"TIME": "202402", "DATA_VALUE": "-", "ITEM_NAME1": "기준금리", "UNIT_NAME": "%", "STAT_NAME": "한국은행 기준금리"},
    ]}})
    res = execute(ecos_provider, "EcosSeries", {"symbol": "722Y001/0101000", "start_date": "2024-01-01", "end_date": "2024-03-01"}, {"ecos_api_key": "K"})
    rows = res.to_records()
    assert rows[0]["date"] == date(2024, 1, 1) and rows[0]["value"] == 1234.5
    assert (rows[0]["symbol"], rows[0]["name"], rows[0]["unit"], rows[0]["stat_name"]) == ("722Y001/0101000", "기준금리", "%", "한국은행 기준금리")
    assert rows[1]["value"] is None
    assert calls[0][0].endswith("/K/json/kr/1/10000/722Y001/M/202401/202403/0101000")


def test_ecos_many_symbols_and_bad_symbol(monkeypatch):
    calls = fake_http(monkeypatch, lambda url, kw: {"StatisticSearch": {"row": [{"TIME": "2024", "DATA_VALUE": "1"}]}}
                      if "/722Y001/" in url else {"RESULT": {"CODE": "INFO-200"}})
    res = execute(ecos_provider, "EcosSeries", {"symbol": "722Y001/0101000, 901Y009/0/A", "cycle": "A"}, {"ecos_api_key": "K"})
    assert [r["symbol"] for r in res.to_records()] == ["722Y001/0101000"]
    assert "/901Y009/A/" in calls[1][0] and calls[1][0].endswith("/0/A") and res.warnings[0].message == "901Y009/0/A: 데이터 없음"
    with pytest.raises(MpError) as exc:
        execute(ecos_provider, "EcosSeries", {"symbol": "722Y001"}, {"ecos_api_key": "K"})
    assert exc.value.status_code == 422


def test_ecos_default_range_and_errors(monkeypatch):
    calls = fake_http(monkeypatch, lambda url, kw: {"RESULT": {"CODE": "INFO-200", "MESSAGE": "없음"}})
    with pytest.raises(EmptyDataError):
        execute(ecos_provider, "EcosSeries", {"symbol": "S/I"}, {"ecos_api_key": "K"})
    today = date.today()
    assert f"/{today.year - 10}{today:%m}/{today:%Y%m}/" in calls[0][0]   # 기본 10년
    fake_http(monkeypatch, lambda url, kw: {"RESULT": {"CODE": "INFO-100", "MESSAGE": "키 오류"}})
    with pytest.raises(UnauthorizedError):
        execute(ecos_provider, "EcosSeries", {"symbol": "S/I"}, {"ecos_api_key": "K"})
    with pytest.raises(MissingCredentialError):
        execute(ecos_provider, "EcosSeries", {"symbol": "S/I"}, {})


# ── KOSIS ──────────────────────────────────────────────
@pytest.fixture
def no_kosis_wait(monkeypatch):
    import MarketPulsePlatform.providers.models.kosis.utils.helpers as helpers

    monkeypatch.setattr(helpers, "SLOT_SECONDS", 0)


def _kosis_rows(code_field, code, prefix=""):
    rows = []
    for y, m, v in [(2024, 1, "100"), (2024, 2, "110"), (2025, 1, "120"), (2025, 2, "99"), (2025, 3, "x")]:
        rows.append({"PRD_DE": f"{y}{m:02d}", "PRD_SE": "M", "DT": v, "ITM_ID": "T10", "ITM_NM": "생산지수",
                     code_field: prefix + code, code_field + "_NM": "반도체 ", "UNIT_NM": "2020＝100",
                     "TBL_NM": "광공업생산지수", "LST_CHN_DE": "2025-04-30"})
    return rows


def test_kosis_indicator_maps_category_computes_changes_and_trims(monkeypatch, no_kosis_wait):
    calls = fake_http(monkeypatch, lambda url, kw: _kosis_rows("C2", "C261"))
    res = execute(kosis_provider, "KosisMiningManufacturingIndex",
                  {"category": "semiconductor", "start_date": "2025-01-01", "end_date": "2025-03-31"}, {"kosis_api_key": "K"})
    params = calls[0][1]["params"]
    assert (params["tblId"], params["itmId"], params["objL1"], params["objL2"]) == ("DT_1F02001", "T10", "00", "C261")
    assert params["startPrdDe"] == "202401"                     # 증감률용 1년 앞부터
    rows = res.to_records()
    assert [r["date"] for r in rows] == [date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1)]   # 요청 기간만
    assert rows[0]["category"] == "semiconductor" and rows[0]["category_name"] == "반도체" and rows[0]["measure"] == "production"
    assert rows[0]["yoy"] == 20.0 and rows[1]["yoy"] == -10.0 and rows[1]["mom"] == -17.5
    assert rows[2]["value"] is None and rows[2]["unit"] == "2020=100"
    assert res.extra["metadata"]["table_name"] == "광공업생산지수"


def test_kosis_product_trade_scales_and_prefix(monkeypatch, no_kosis_wait):
    from MarketPulsePlatform.providers.models.kosis.utils.helpers import PRODUCT_TRADE_PREFIX

    fake_http(monkeypatch, lambda url, kw: _kosis_rows("C1", "781", PRODUCT_TRADE_PREFIX))
    rows = execute(kosis_provider, "KosisProductTrade", {"category": "passenger_car", "start_date": "2025-01-01"}, {"kosis_api_key": "K"}).to_records()
    assert rows[0]["value"] == 120_000 and rows[0]["unit"] == "USD" and rows[0]["flow"] == "export" and rows[0]["category_id"] == "781"


def test_kosis_series_symbol_codes_and_rows(monkeypatch, no_kosis_wait):
    calls = fake_http(monkeypatch, lambda url, kw: _kosis_rows("C1", "C261"))
    res = execute(kosis_provider, "KosisSeries", {"symbol": "101/DT_1F02001/T10, 101/DT_X/T1/A/B", "start_date": "2025-01-01"},
                  {"kosis_api_key": "K"})
    first, second = calls[0][1]["params"], calls[1][1]["params"]
    assert (first["tblId"], first["itmId"], first["objL1"], first["objL2"]) == ("DT_1F02001", "T10", "ALL", "")
    assert (second["tblId"], second["itmId"], second["objL1"], second["objL2"]) == ("DT_X", "T1", "A", "B")
    row = res.to_records()[0]
    assert (row["symbol"], row["name"], row["value"], row["unit"]) == ("101/DT_1F02001/T10/C261", "생산지수 · 반도체", 100.0, "2020=100")
    assert set(res.extra["metadata"]) == {"101/DT_1F02001/T10", "101/DT_X/T1/A/B"}


def test_kosis_bad_category_is_422_and_errors(monkeypatch, no_kosis_wait):
    with pytest.raises(MpError) as exc:
        execute(kosis_provider, "KosisCapacityUtilization", {"category": "nope"}, {"kosis_api_key": "K"})
    assert exc.value.status_code == 422
    fake_http(monkeypatch, lambda url, kw: {"err": "40", "errMsg": "한도"})
    with pytest.raises(MpError) as exc:
        execute(kosis_provider, "KosisSeries", {"symbol": "101/T"}, {"kosis_api_key": "K"})
    assert (exc.value.status_code, exc.value.code) == (429, "rate_limited")


# ── KRX ────────────────────────────────────────────────
def test_krx_etf_list(monkeypatch):
    fake_http(monkeypatch, lambda url, kw: {"result": {"etfItemList": [{"itemcode": "069500", "itemname": "KODEX 200"}, {"itemcode": ""}]}})
    rows = execute(krx_provider, "StockList", {"asset_class": "etf"}).to_records()
    assert rows == [{"ticker_cd": "069500", "ticker_nm": "KODEX 200", "asset_type": "etf", "exchange": "KRX_ETF",
                     "country": "KR", "curr": "KRW", "sector": None, "is_active": True}]   # industry 는 db 만 주는 칸 — 표준에 없다


def test_krx_rejects_foreign_market():
    with pytest.raises(MpError) as exc:
        execute(krx_provider, "StockList", {"market": "NYSE"})
    assert exc.value.status_code == 422


def test_krx_bond_helpers():
    from MarketPulsePlatform.providers.models.krx.utils.helpers import classify, maturity, slug

    assert (classify("국고채 3년"), maturity("국고채 3년"), slug("국고채 3년")) == ("treasury", "3Y", "KR_국고채_3년")
    assert (classify("CD 91일"), maturity("CD 91일")) == ("cd", "91D")


# ── KIS ────────────────────────────────────────────────
def test_kis_ranking_token_and_sign(monkeypatch):
    import MarketPulsePlatform.providers.models.kis.utils.helpers as rest

    rest._tokens.clear()

    def handler(url, kw):
        if url.endswith("/oauth2/tokenP"):
            assert kw["method"] == "POST" and kw["json_body"]["appkey"] == "A"
            return {"access_token": "TOKEN", "expires_in": 86400}
        assert kw["headers"]["authorization"] == "Bearer TOKEN" and kw["headers"]["tr_id"] == "FHPST01700000"
        assert kw["params"]["fid_input_iscd"] == "0001" and kw["params"]["fid_rank_sort_cls_code"] == "1"
        return {"output": [
            {"stck_shrn_iscd": "005930", "hts_kor_isnm": "삼성전자", "stck_prpr": "70000", "prdy_ctrt": "3.5", "prdy_vrss_sign": "5", "acml_vol": "10"},
            {"stck_shrn_iscd": "000660", "stck_prpr": "1", "prdy_ctrt": "1", "acml_vol": "1"},
        ]}

    calls = fake_http(monkeypatch, handler)
    creds = {"kis_appkey": "A", "kis_appsecret": "S"}
    res = execute(kis_provider, "StockRanking", {"sort_by": "losers", "market": "kospi", "limit": 1}, creds)
    assert res.to_records() == [{"stk_cd": "005930", "stk_nm": "삼성전자", "curr": "KRW", "close_price": 70000.0,
                                 "change_rate": -3.5, "volume": 10, "trade_value": 700000.0}]   # volume · trade_value 는 kis 칸
    execute(kis_provider, "StockRanking", {"sort_by": "losers", "market": "kospi"}, creds)
    assert sum(url.endswith("tokenP") for url, _ in calls) == 1   # 토큰은 한 번만 받는다
    with pytest.raises(MissingCredentialError) as exc:
        execute(kis_provider, "StockRanking", {}, {"kis_appkey": "A"})
    assert exc.value.detail["missing"] == ["kis_appsecret"]


# ── QuantLib ───────────────────────────────────────────
def test_quantlib_black_scholes():
    pytest.importorskip("QuantLib")
    rows = execute(quantlib_provider, "OptionPricing", {
        "option_type": "call", "spot": 100, "strike": 100, "volatility": 0.2, "risk_free_rate": 0.05,
        "expiry": "2027-01-01", "evaluation_date": "2026-01-01",
    }).to_records()
    assert 10.0 < rows[0]["npv"] < 11.0 and 0.6 < rows[0]["delta"] < 0.7   # 1년 ATM 콜 ≈ 10.45


def test_quantlib_validates_before_import():
    with pytest.raises(MpError) as exc:
        execute(quantlib_provider, "OptionPricing", {"option_type": "call", "spot": -1, "strike": 100, "volatility": 0.2, "expiry": "2027-01-01"})
    assert exc.value.status_code == 422
