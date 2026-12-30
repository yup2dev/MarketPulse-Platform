"""키 없는 공개 원출처 provider — FINRA · OFR · PortWatch · 뉴욕 연준 · 재무부 · CFTC · Kalshi · Epoch · FinMind · DefiLlama (HTTP 는 가짜)."""
import io
import ssl
import zipfile

import pytest

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core import MpError
from MarketPulsePlatform.core.common import EmptyDataError, InvalidParamsError, UpstreamError
from tests.test_providers_us import execute, fake_http


def rows_of(result):
    """오래된 것부터 (실행기는 최신을 위로 올린다)."""
    return sorted(result.to_records(), key=lambda r: str(r["date"]))


def day(row):
    return str(row["date"])[:10]


# ── FINRA ─────────────────────────────────────────────────
def margin_xlsx(head="Debit Balances in Customers' Securities Margin Accounts"):
    text = lambda ref, v: f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
    body = (f'<row r="1">{text("A1", "Year-Month")}{text("B1", head)}{text("C1", "Free Credit Balances in Customers&apos; Cash Accounts")}</row>'
            f'<row r="2">{text("A2", "2026-11")}<c r="B2"><v>1360714</v></c><c r="C2"><v>214410</v></c></row>'
            f'<row r="3">{text("A3", "2026-10")}<c r="C3"><v>210290</v></c></row>'        # 빈 칸이 있어도 옆 칸 값을 끌어오지 않는다
            f'<row r="4">{text("A4", "2026-09")}<c r="B4"><v>1480054</v></c></row>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')
    return out.getvalue()


def test_finra_margin_debt(monkeypatch):
    from MarketPulsePlatform.providers.models.finra import finra_provider

    content = margin_xlsx()

    async def fake(url, **kw):
        return content

    monkeypatch.setattr(http, "amake_bytes_request", fake)
    rows = rows_of(execute(finra_provider, "FinraSeries", {"symbol": "margin_debt"}))
    assert [(day(r), r["value"], r["unit"]) for r in rows] == [("2026-09-01", 1480054e6, "USD"), ("2026-11-01", 1360714e6, "USD")]
    assert len(rows_of(execute(finra_provider, "FinraSeries", {"symbol": "MARGIN_DEBT", "start_date": "2026-10-01"}))) == 1
    with pytest.raises(InvalidParamsError, match="모르는 계열"):
        execute(finra_provider, "FinraSeries", {"symbol": "DEBT"})
    content = margin_xlsx(head="Something Else")
    with pytest.raises(UpstreamError, match="없는 칸"):
        execute(finra_provider, "FinraSeries", {"symbol": "MARGIN_DEBT"})


# ── OFR ───────────────────────────────────────────────────
def test_ofr_stress_index(monkeypatch):
    from MarketPulsePlatform.providers.models.ofr import ofr_provider

    fake_http(monkeypatch, lambda url, kw: "Date,OFR FSI,Credit\n2026-12-24,-2.32,-0.78\n2026-12-25,-2.39,\n", kind="text")
    rows = rows_of(execute(ofr_provider, "OfrSeries", {"symbol": "FSI,CREDIT"}))
    assert [(day(r), r["symbol"], r["value"]) for r in rows] == [("2026-12-24", "FSI", -2.32), ("2026-12-24", "CREDIT", -0.78), ("2026-12-25", "FSI", -2.39)]
    with pytest.raises(UpstreamError):
        execute(ofr_provider, "OfrSeries", {"symbol": "FUNDING"})


# ── PortWatch ─────────────────────────────────────────────
def test_portwatch_reads_every_page_and_reports_errors(monkeypatch):
    from MarketPulsePlatform.providers.models.portwatch import portwatch_provider

    def ship(d, port, n, tankers):
        return {"attributes": {"date": d, "portname": port, "n_total": n, "n_tanker": tankers, "n_container": 0}}

    pages = {0: {"features": [ship("2026-12-26", "Strait of Hormuz", 3, 1), ship("2026-12-26", "Suez Canal", 40, 12)], "exceededTransferLimit": True},
             2: {"features": [ship("2026-12-27", "Strait of Hormuz", 2, 0)]}}
    calls = fake_http(monkeypatch, lambda url, kw: pages[kw["params"]["resultOffset"]])
    rows = rows_of(execute(portwatch_provider, "PortwatchSeries", {"symbol": "HORMUZ,HORMUZ/tanker", "start_date": "2026-12-01"}))
    assert [(day(r), r["symbol"], r["value"]) for r in rows] == [
        ("2026-12-26", "HORMUZ", 3), ("2026-12-26", "HORMUZ/tanker", 1), ("2026-12-27", "HORMUZ", 2), ("2026-12-27", "HORMUZ/tanker", 0)]
    assert len(calls) == 2 and "'Strait of Hormuz'" in calls[0][1]["params"]["where"] and "Suez" not in calls[0][1]["params"]["where"]
    fake_http(monkeypatch, lambda url, kw: {"error": {"message": "bad where"}})                 # 오류도 200 으로 온다
    with pytest.raises(UpstreamError, match="bad where"):
        execute(portwatch_provider, "PortwatchSeries", {"symbol": "HORMUZ"})


# ── 뉴욕 연준 ─────────────────────────────────────────────
def test_nyfed_shares_one_call_between_series(monkeypatch):
    from MarketPulsePlatform.providers.models.nyfed import nyfed_provider

    def answer(url, kw):
        if "effr" in url:
            return {"refRates": [{"effectiveDate": "2026-12-28", "percentRate": 4.14, "targetRateTo": 4.25, "targetRateFrom": 4.0}]}
        if "soma" in url:
            return {"soma": {"summary": [{"asOfDate": "2003-07-09", "total": "1"}, {"asOfDate": "2026-12-23", "total": "6373666064178.30"}]}}
        return {"repo": {"operations": [{"operationDate": "2026-12-29", "totalAmtAccepted": 5}, {"operationDate": "2026-12-29", "totalAmtAccepted": 7}]}}

    calls = fake_http(monkeypatch, answer)
    rows = execute(nyfed_provider, "NyfedSeries", {"symbol": "EFFR,TARGET_UPPER,SOMA,RRP", "start_date": "2026-01-01", "end_date": "2026-12-30"}).to_records()
    assert {r["symbol"]: r["value"] for r in rows} == {"EFFR": 4.14, "TARGET_UPPER": 4.25, "SOMA": 6373666064178.30, "RRP": 12}
    assert len(rows) == 4 and len(calls) == 3                                                    # 2003년 SOMA 는 기간 밖


# ── 재무부 ────────────────────────────────────────────────
def test_treasury_cash_joins_renamed_accounts(monkeypatch):
    from MarketPulsePlatform.providers.models.treasury import treasury_provider

    data = [("2021-09-30", "Federal Reserve Account", "200", "215"), ("2021-10-01", "Treasury General Account (TGA)", "215", "173"),
            ("2022-04-18", "Treasury General Account (TGA) Closing Balance", "900", "null"),
            ("2022-04-18", "Treasury General Account (TGA) Opening Balance", "1", "null")]
    body = {"data": [dict(zip(("record_date", "account_type", "open_today_bal", "close_today_bal"), r)) for r in data], "meta": {"total-count": 4}}
    calls = fake_http(monkeypatch, lambda url, kw: body)
    rows = rows_of(execute(treasury_provider, "TreasurySeries", {"symbol": "TGA", "start_date": "2021-01-01"}))
    assert [(day(r), r["value"]) for r in rows] == [("2021-09-30", 215e6), ("2021-10-01", 173e6), ("2022-04-18", 900e6)]
    assert "account_type" not in calls[0][1]["params"]["filter"]                                 # 괄호 든 이름이 필터에서 조용히 빠진다
    body["meta"]["total-count"] = 5
    with pytest.raises(UpstreamError, match="한 쪽"):
        execute(treasury_provider, "TreasurySeries", {"symbol": "TGA"})


def test_treasury_auctions_merge_two_sources(monkeypatch):
    from MarketPulsePlatform.providers.models.treasury import treasury_provider
    from MarketPulsePlatform.providers.models.treasury.utils.helpers import AUCTION_FIELDS

    def auction(source, **values):
        base = {"cusip": "A", "date": "2026-10-07", "term": "9-Year 10-Month", "reopening": "Yes", "offering": "39000000000", "high_yield": "4.9",
                "bid_to_cover": "2.77", "accepted": "200", "dealer": "10", "direct": "50", "indirect": "140", "inflation": "No", "floating": "No"}
        return {AUCTION_FIELDS[k][source]: v for k, v in (base | values).items()}

    old = [auction(0), auction(0, cusip="TIPS", inflation="Yes"), auction(0, cusip="LATER", bid_to_cover="null")]
    new = [auction(1, date="2026-10-07T00:00:00", bid_to_cover="2.78"), auction(1, cusip="B", date="2026-12-29T00:00:00", term="7-Year", reopening="No")]
    fake_http(monkeypatch, lambda url, kw: {"data": old, "meta": {"total-count": 3}} if "fiscaldata" in url else new if kw["params"]["type"] == "Note" else [])
    rows = rows_of(execute(treasury_provider, "TreasuryAuctions", {"start_date": "2026-01-01", "end_date": "2026-12-30"}))
    assert [(r["cusip"], r["term"], r["reopening"], r["bid_to_cover"]) for r in rows] == [("A", "10Y", True, 2.78), ("B", "7Y", False, 2.77)]
    assert (rows[0]["dealer_pct"], rows[0]["direct_pct"], rows[0]["indirect_pct"]) == (5, 25, 70)


# ── CFTC ──────────────────────────────────────────────────
def test_cftc_asks_each_report_once(monkeypatch):
    from MarketPulsePlatform.providers.models.cftc import cftc_provider

    answers = {"gpe5-46if": [{"day": "2026-12-21T00:00:00.000", "code": "043602", "oi": "100", "longs": "10", "shorts": "40"}], "72hh-3qpy": []}
    calls = fake_http(monkeypatch, lambda url, kw: next(v for k, v in answers.items() if k in url))
    result = execute(cftc_provider, "CftcSeries", {"symbol": "043602/net,043602/oi,088691/net"})
    assert [(r["symbol"], r["value"], day(r)) for r in result.to_records()] == [("043602/net", -30, "2026-12-21"), ("043602/oi", 100, "2026-12-21")]
    assert len(calls) == 2 and any("088691/net" in str(w.message) for w in result.warnings)
    with pytest.raises(InvalidParamsError):
        execute(cftc_provider, "CftcSeries", {"symbol": "043602"})


# ── Kalshi ────────────────────────────────────────────────
def test_kalshi_odds_sum_to_one_per_meeting(monkeypatch):
    from MarketPulsePlatform.providers.models.kalshi import kalshi_provider

    market = lambda code, bid, ask: {"ticker": f"KXFEDDECISION-27JAN-{code}", "yes_bid_dollars": bid, "yes_ask_dollars": ask, "volume_fp": "10.0"}
    events = [{"strike_date": "2027-01-28T03:00:00Z", "markets": [market("H0", "0.20", "0.22"), market("H25", "0.80", "0.88")]},
              {"strike_date": "2027-03-17T18:00:00Z", "markets": [market("H0", "0", "0")]}]
    fake_http(monkeypatch, lambda url, kw: {"events": events})
    rows = execute(kalshi_provider, "FedOdds", {}).to_records()
    assert {r["outcome"]: r["probability"] for r in rows} == {"H0": pytest.approx(0.2), "H25": pytest.approx(0.8)}
    assert {str(r["meeting"])[:10] for r in rows} == {"2027-01-27"}                              # UTC 새벽 = 미국 전날


# ── Epoch AI ──────────────────────────────────────────────
def test_epoch_joins_owner_to_timeline(monkeypatch):
    from MarketPulsePlatform.providers.models.epoch import epoch_provider

    sites = 'Name,Owner,Country\nA,"Meta #confident, Blue Owl #likely",United States\nB,,China\n'
    times = "Data center,Date,Power (MW)\nA,2026-01-01,100\nA,2027-01-01,300.5\nB,2026-01-01,\nB,2026-02-01,7\n"
    fake_http(monkeypatch, lambda url, kw: times if "timelines" in url else sites, kind="text")
    rows = rows_of(execute(epoch_provider, "AiDatacenters", {}))
    assert [(r["name"], r["owner"], r["power_mw"]) for r in rows] == [("A", "Meta", 100), ("B", None, 7), ("A", "Meta", 300.5)]


# ── FinMind ───────────────────────────────────────────────
def test_finmind_uses_the_month_the_revenue_was_made(monkeypatch):
    from MarketPulsePlatform.providers.models.finmind import finmind_provider

    fake_http(monkeypatch, lambda url, kw: {"status": 200, "msg": "success", "data": [
        {"date": "2026-12-01", "revenue": 561906541000, "revenue_year": 2026, "revenue_month": 11}] if kw["params"]["data_id"] == "2330" else []})
    result = execute(finmind_provider, "MonthlyRevenue", {"symbol": "2330, 2317"})
    row, = result.to_records()
    assert (day(row), row["name"], row["value"], row["unit"]) == ("2026-11-01", "TSMC", 561906541000, "TWD")
    assert any("2317" in str(w.message) for w in result.warnings)
    with pytest.raises(InvalidParamsError):
        execute(finmind_provider, "MonthlyRevenue", {"symbol": "TSM"})
    fake_http(monkeypatch, lambda url, kw: {"status": 402, "msg": "limit"})
    with pytest.raises(UpstreamError, match="limit"):
        execute(finmind_provider, "MonthlyRevenue", {"symbol": "2330"})


# ── DefiLlama ─────────────────────────────────────────────
def test_defillama_stablecoin_supply(monkeypatch):
    from MarketPulsePlatform.providers.models.defillama import defillama_provider

    fake_http(monkeypatch, lambda url, kw: [{"date": "1798588800", "totalCirculatingUSD": {"peggedUSD": 2.78e11, "peggedEUR": 1.3e9}},
                                            {"date": "1511913600", "totalCirculatingUSD": {"peggedUSD": 1e5}}])
    rows = rows_of(execute(defillama_provider, "StablecoinSupply", {"symbol": "USD", "start_date": "2020-01-01"}))
    assert [(day(r), r["value"]) for r in rows] == [("2026-12-30", 2.78e11)]
    with pytest.raises(EmptyDataError):
        execute(defillama_provider, "StablecoinSupply", {"symbol": "KRW"})


def test_https_is_always_verified():
    """인증서 묶음을 더할 뿐 검증은 끄지 않는다."""
    context = http.ssl_context()
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_public_source_failure_is_an_mp_error(monkeypatch):
    from MarketPulsePlatform.providers.models.kalshi import kalshi_provider

    fake_http(monkeypatch, lambda url, kw: {"events": []})
    with pytest.raises(MpError):
        execute(kalshi_provider, "FedOdds", {})
