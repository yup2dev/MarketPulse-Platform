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


# ── DART ───────────────────────────────────────────────
def _dart_zip(xml: str) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("CORPCODE.xml", xml)
    return buf.getvalue()


DART_CORPS = _dart_zip(
    "<result><list><corp_code>00126380</corp_code><corp_name>삼성전자</corp_name><stock_code>005930</stock_code></list>"
    "<list><corp_code>00999999</corp_code><corp_name>비상장</corp_name><stock_code> </stock_code></list></result>"
)
Y = date.today().year


def _item(sj, account_id, name, this=None, add=None, frm=None, bfe=None):
    return {"sj_div": sj, "account_id": account_id, "account_nm": name, "thstrm_amount": this, "thstrm_add_amount": add,
            "frmtrm_amount": frm, "bfefrmtrm_amount": bfe, "currency": "KRW", "rcept_no": "R"}


def _dart_reports():
    """(사업연도, 보고서) → list. 올해 사업보고서는 아직 없다 (013)."""
    out = {
        # 작년 사업보고서 — 전기 값(280)이 재작년 보고서의 원래 값(270)을 고친다
        (Y - 1, "11011"): [
            _item("IS", "ifrs-full_Revenue", "매출액", "300", frm="280", bfe="250"),
            _item("IS", "-표준계정코드 미사용-", "영업이익(손실)", "30", frm="28"),
            _item("IS", "ifrs-full_ProfitLoss", "당기순이익", "20", frm="18", bfe="15"),
            _item("IS", "ifrs-full_BasicEarningsLossPerShare", "기본주당이익", "1,500"),
            _item("BS", "ifrs-full_Assets", "자산총계", "1000", frm="900", bfe="800"),
            _item("CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", "100", frm="90"),
            _item("CF", "ifrs-full_PurchaseOfPropertyPlantAndEquipment", "유형자산의 취득", "-40", frm="-30"),
        ],
        (Y - 2, "11011"): [_item("IS", "ifrs-full_Revenue", "매출액", "270", frm="245")],
    }
    # 작년 분기 — 손익은 3개월 값 + 누적, 현금흐름은 누적, 재무상태는 기간 말
    for code, q3m, cum, ocf, assets in (("11013", "60", "60", "20", "910"), ("11012", "70", "130", "45", "940"), ("11014", "80", "210", "70", "960")):
        out[(Y - 1, code)] = [
            _item("IS", "ifrs-full_Revenue", "매출액", q3m, add=cum),
            _item("BS", "ifrs-full_Assets", "자산총계", assets),
            _item("CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", ocf),
        ]
    return out


DART_FILINGS = {
    "A": [{"report_nm": "분기보고서 (2026.09)", "rcept_no": "20261114000001", "flr_nm": "삼성전자", "rcept_dt": "20261114", "rm": ""}],
    "B": [{"report_nm": "[기재정정]주요사항보고서(자기주식취득결정)", "rcept_no": "20261201000002", "flr_nm": "삼성전자",
           "rcept_dt": "20261201", "rm": "유"}],
    "D": [{"report_nm": "임원ㆍ주요주주특정증권등소유상황보고서", "rcept_no": "20261210000003", "flr_nm": "홍길동", "rcept_dt": "20261210"}],
}


def dart_http(monkeypatch, reports=None, fs_divs=("CFS",), company=None, corps=DART_CORPS):
    from MarketPulsePlatform.providers.models.dart.utils import helpers

    monkeypatch.setattr(helpers, "_corps", {"at": 0.0, "map": {}})
    monkeypatch.setattr(helpers, "_months", {})
    reports = _dart_reports() if reports is None else reports
    calls = []

    async def fake_bytes(url, **kw):
        calls.append((url, kw))
        return corps

    async def fake_json(url, **kw):
        p = kw["params"]
        calls.append((url, kw))
        if url.endswith("/company.json"):
            return company or {"status": "000", "acc_mt": "12"}
        if url.endswith("/list.json"):
            rows = DART_FILINGS.get(p["pblntf_ty"])
            return {"status": "000", "total_page": 1, "list": rows} if rows else {"status": "013", "message": "없음"}
        rows = reports.get((int(p["bsns_year"]), p["reprt_code"])) if p["fs_div"] in fs_divs else None
        return {"status": "000", "list": rows} if rows else {"status": "013", "message": "조회된 데이타가 없습니다."}

    monkeypatch.setattr(http, "amake_bytes_request", fake_bytes)
    monkeypatch.setattr(http, "amake_json_request", fake_json)
    return calls


DART_KEY = {"dart_api_key": "K"}


def test_dart_corp_codes_parse_listed_only_with_real_layout():
    """실제 corpCode.xml 꼴(들여쓰기 · 영문명 · 수정일 · &amp;) — 상장사만, 이름의 엔티티는 푼다."""
    from MarketPulsePlatform.providers.models.dart.utils.helpers import parse_corp_codes

    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<result>',
             '    <list>', '        <corp_code>00434003</corp_code>', '        <corp_name>다코</corp_name>',
             '        <corp_eng_name>Daco corporation</corp_eng_name>', '        <stock_code> </stock_code>',
             '        <modify_date>20170630</modify_date>', '    </list>',
             '    <list>', '        <corp_code>00126380</corp_code>', '        <corp_name>삼성전자</corp_name>',
             '        <corp_eng_name>SAMSUNG ELECTRONICS CO,.LTD</corp_eng_name>', '        <stock_code>005930</stock_code>',
             '        <modify_date>20250401</modify_date>', '    </list>',
             '    <list>', '        <corp_code>01234567</corp_code>', '        <corp_name>에이&amp;비</corp_name>',
             '        <corp_eng_name>A&amp;B</corp_eng_name>', '        <stock_code>0088M0</stock_code>',
             '        <modify_date>20250401</modify_date>', '    </list>', '</result>']
    xml = '\n'.join(lines)
    assert parse_corp_codes(_dart_zip(xml)) == {"005930": ("00126380", "삼성전자"), "0088M0": ("01234567", "에이&비")}


def test_dart_corp_codes_loaded_once_for_concurrent_requests(monkeypatch):
    """서버가 막 떴을 때 여러 요청이 함께 와도 목록은 한 번만 받는다."""
    import asyncio

    from MarketPulsePlatform.providers.models.dart.utils import helpers

    calls = dart_http(monkeypatch)

    async def many():
        return await asyncio.gather(*(helpers.corp_for("005930", "K") for _ in range(5)))

    assert asyncio.run(many()) == [("00126380", "삼성전자")] * 5
    assert len([c for c in calls if c[0] == helpers.CORP_CODE_URL]) == 1


def test_dart_income_annual_latest_report_wins(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    calls = dart_http(monkeypatch)
    rows = execute(dart_provider, "IncomeStatement", {"symbol": "005930.KS", "limit": 3}, DART_KEY).to_records()
    assert calls[0][1]["params"] == {"crtfc_key": "K"} and calls[1][1]["params"]["corp_code"] == "00126380"
    got = [(r["line_item"], str(r["period_ending"]), r["value"]) for r in rows]
    assert got == [
        ("Revenue", f"{Y - 1}-12-31", 300.0), ("Revenue", f"{Y - 2}-12-31", 280.0), ("Revenue", f"{Y - 3}-12-31", 250.0),
        ("Operating Income", f"{Y - 1}-12-31", 30.0), ("Operating Income", f"{Y - 2}-12-31", 28.0),     # 계정명으로 찾음
        ("Net Income", f"{Y - 1}-12-31", 20.0), ("Net Income", f"{Y - 2}-12-31", 18.0), ("Net Income", f"{Y - 3}-12-31", 15.0),
        ("EPS (Basic)", f"{Y - 1}-12-31", 1500.0),
    ]
    assert rows[0]["symbol"] == "005930" and rows[0]["fiscal_year"] == str(Y - 1) and rows[0]["fiscal_period"] == "FY"
    assert rows[0]["report"] == "사업보고서" and rows[0]["fs_div"] == "CFS" and rows[0]["unit"] == "KRW"
    assert rows[-1]["unit"] == "KRW/shares" and rows[3]["account_name"] == "영업이익(손실)"


def test_dart_quarters_three_month_income_and_cumulative_cash_flow(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    dart_http(monkeypatch)
    rows = execute(dart_provider, "Financials", {"symbol": "005930", "period": "quarter", "limit": 4}, DART_KEY).to_records()
    pick = lambda stmt, name: [(str(r["period_ending"]), r["value"], r["fiscal_period"]) for r in rows
                               if r["statement"] == stmt and r["line_item"] == name]
    assert pick("income", "Revenue") == [
        (f"{Y - 1}-12-31", 90.0, "Q4"),     # 연간 300 − 3분기 누적 210
        (f"{Y - 1}-09-30", 80.0, "Q3"), (f"{Y - 1}-06-30", 70.0, "Q2"), (f"{Y - 1}-03-31", 60.0, "Q1"),
    ]
    assert pick("cash_flow", "Operating Cash Flow") == [
        (f"{Y - 1}-12-31", 30.0, "Q4"), (f"{Y - 1}-09-30", 25.0, "Q3"), (f"{Y - 1}-06-30", 25.0, "Q2"), (f"{Y - 1}-03-31", 20.0, "Q1"),
    ]
    assert pick("balance", "Total Assets")[0] == (f"{Y - 1}-12-31", 1000.0, "Q4") and len(pick("balance", "Total Assets")) == 4
    assert pick("income", "EPS (Basic)") == []                       # 주당이익은 Q4 를 만들지 않는다
    assert pick("cash_flow", "Capital Expenditure") == []            # 분기 보고서에 없다 — 사업보고서 하나로는 Q4 를 못 만든다


def test_dart_cash_flow_outflow_positive_and_free_cash_flow(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    dart_http(monkeypatch)
    rows = execute(dart_provider, "CashFlow", {"symbol": "005930", "limit": 2}, DART_KEY).to_records()
    got = {(r["line_item"], str(r["period_ending"])): r["value"] for r in rows}
    assert got[("Capital Expenditure", f"{Y - 1}-12-31")] == 40.0          # 지출은 양수로
    assert got[("Free Cash Flow", f"{Y - 1}-12-31")] == 60.0 and got[("Free Cash Flow", f"{Y - 2}-12-31")] == 60.0
    assert rows[-1]["account_id"] == "derived"


def test_dart_separate_statements_and_fiscal_month(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    # 연결이 없는 회사 → 별도 · 3월 결산 → 기간 끝은 3월 말
    reports = {(Y - 1, "11011"): [_item("CIS", "ifrs-full_Revenue", "수익(매출액)", "10")]}
    dart_http(monkeypatch, reports=reports, fs_divs=("OFS",), company={"status": "000", "acc_mt": "03"})
    rows = execute(dart_provider, "IncomeStatement", {"symbol": "A005930", "limit": 1}, DART_KEY).to_records()
    assert [(r["line_item"], str(r["period_ending"]), r["fs_div"]) for r in rows] == [("Revenue", f"{Y - 1}-03-31", "OFS")]


def test_dart_errors(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider
    from MarketPulsePlatform.core import NotFoundError

    dart_http(monkeypatch)
    with pytest.raises(MissingCredentialError):
        execute(dart_provider, "Financials", {"symbol": "005930"}, {})
    with pytest.raises(NotFoundError):
        execute(dart_provider, "Financials", {"symbol": "AAPL"}, DART_KEY)            # 국내 종목 코드가 아니다
    with pytest.raises(NotFoundError):
        execute(dart_provider, "Financials", {"symbol": "000001"}, DART_KEY)          # 고유번호 목록에 없다
    with pytest.raises(EmptyDataError):
        dart_http(monkeypatch, reports={})
        execute(dart_provider, "Financials", {"symbol": "005930"}, DART_KEY)
    dart_http(monkeypatch, corps='<?xml version="1.0"?><result><status>010</status><message>등록되지 않은 키</message></result>'.encode())
    with pytest.raises(UnauthorizedError):
        execute(dart_provider, "Financials", {"symbol": "005930"}, DART_KEY)


def test_dart_helpers():
    from MarketPulsePlatform.providers.models.dart.utils.helpers import amount, normalize_symbol, period_end, report_keys

    assert [normalize_symbol(s) for s in ("005930", "005930.ks", "A005930", " 035720.KQ ")] == ["005930"] * 3 + ["035720"]
    assert (amount("1,234"), amount("-5"), amount(""), amount("-"), amount(None)) == (1234.0, -5.0, None, None, None)
    assert period_end(2025, 12, "Q1") == date(2025, 3, 31) and period_end(2025, 3, "Q3") == date(2024, 12, 31)
    assert report_keys("annual", 2, date(2026, 5, 1)) == [(2026, "11011"), (2025, "11011"), (2024, "11011")]
    assert len(report_keys("quarter", 8, date(2026, 5, 1))) == 12


def test_dart_financials_include_ratios(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    dart_http(monkeypatch)
    rows = execute(dart_provider, "Financials", {"symbol": "005930", "limit": 2}, DART_KEY).to_records()
    ratios = {(r["line_item"], str(r["period_ending"])): r["value"] for r in rows if r["statement"] == "ratios"}
    assert ratios[("Operating Margin", f"{Y - 1}-12-31")] == 10.0          # 30 / 300
    assert ratios[("ROA", f"{Y - 1}-12-31")] == 2.0                         # 20 / 1000
    assert ratios[("Revenue Growth", f"{Y - 1}-12-31")] == round((300 / 280 - 1) * 100, 2)
    assert ratios[("FCF Margin", f"{Y - 1}-12-31")] == 20.0                 # (100 − 40) / 300
    assert all(r["unit"] == "%" and r["fs_div"] == "CFS" for r in rows if r["statement"] == "ratios")


def test_ratio_rows_quarter_annualizes_and_skips_bad_denominators():
    from MarketPulsePlatform.core.common.ratios import ratio_rows

    rows = [
        {"symbol": "X", "statement": "income", "period_ending": "2026-03-31", "line_item": "Net Income", "value": 10.0},
        {"symbol": "X", "statement": "balance", "period_ending": "2026-03-31", "line_item": "Total Equity", "value": 200.0},
        {"symbol": "X", "statement": "income", "period_ending": "2025-12-31", "line_item": "Net Income", "value": 10.0},
        {"symbol": "X", "statement": "balance", "period_ending": "2025-12-31", "line_item": "Total Equity", "value": -5.0},
    ]
    got = [(r["line_item"], r["period_ending"], r["value"]) for r in ratio_rows(rows, "quarter")]
    assert got == [("ROE", "2026-03-31", 20.0)]                              # 10 × 4 / 200, 자본 잠식 기간은 비운다


def test_dart_company_filings(monkeypatch):
    from MarketPulsePlatform.providers.models.dart import dart_provider

    calls = dart_http(monkeypatch)
    rows = execute(dart_provider, "CompanyFilings", {"symbol": "005930", "form_type": "10-K,10-Q"}, DART_KEY).to_records()
    asked = [c[1]["params"]["pblntf_ty"] for c in calls if c[0].endswith("/list.json")]
    assert asked == ["A", "B", "C", "E", "F", "I"]                          # SEC 서식은 무시 — 지분공시(D) 뺀 기본 유형
    assert [(str(r["filing_date"]), r["form_type"], r["periodic"]) for r in rows] == [
        ("2026-12-01", "주요사항보고서", False), ("2026-11-14", "분기보고서", True),
    ]
    assert rows[0]["url"].endswith("rcpNo=20261201000002") and rows[0]["title"].startswith("[기재정정]")
    rows = execute(dart_provider, "CompanyFilings", {"symbol": "005930", "form_type": "d"}, DART_KEY).to_records()
    assert [r["filer"] for r in rows] == ["홍길동"]
    with pytest.raises(EmptyDataError):
        execute(dart_provider, "CompanyFilings", {"symbol": "005930", "form_type": "J"}, DART_KEY)
