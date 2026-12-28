"""SEC 도우미 — 종목 → CIK · companyfacts(XBRL) 받기 · 재무제표 세 개로 펴기.

공식 문서: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
  종목 → CIK   https://www.sec.gov/files/company_tickers.json   {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}, …}
  재무 사실    https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json
               facts["us-gaap"][태그]["units"]["USD"] = [{start?, end, val, fy, fp, form, filed, frame?}, …]
  키는 없다. 대신 User-Agent 에 '이름 + 메일' 꼴을 적어야 한다 (없으면 403). 초당 10회까지.
  User-Agent 는 환경 변수 SEC_USER_AGENT 로 바꾼다.

재무제표 만들기 (statement_rows):
  · 계정마다 us-gaap 태그 후보를 순서대로 본다 — 기간마다 값이 있는 첫 태그를 쓴다 (회사 · 연도마다 태그가 다르다).
  · 흐름 값(손익 · 현금흐름): 연간 = 기간 340~390일, 분기 = 75~105일.
    10-Q 의 현금흐름은 누적(6개월 · 9개월)이라, 시작일이 같은 누적 값의 차이로 분기 값을 만든다 (Q4 = 연간 − 9개월).
  · 잔액 값(재무상태): 연간 = 10-K 의 회계연도 말, 분기 = 10-Q · 10-K 의 기간 말.
  · 같은 기간을 여러 공시가 주면 값은 가장 늦게 낸 것(정정 반영), 회계연도 · 분기 표기는 처음 낸 것.
  · 기간은 기준 계정(매출 · 순이익 · 자산 …)이 있는 기간 끝 중 최근 limit 개.
"""
import os
import time
from datetime import date
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import EmptyDataError, HttpStatusError, NotFoundError

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
DEFAULT_USER_AGENT = "MarketPulsePlatform admin@marketpulse.invalid"
TICKERS_TTL = 24 * 60 * 60

PERIOD_CHOICES = ["annual", "quarter"]
STATEMENT_CHOICES = ["income", "balance", "cash_flow"]

ANNUAL_DAYS = (340, 390)
QUARTER_DAYS = (75, 105)
FORMS = ("10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "10-KT/A")

#: 계정 = (이름, us-gaap 태그 후보, 단위, 기준 계정 여부). 순서 = 화면 순서
STATEMENTS: dict[str, list[tuple[str, tuple[str, ...], str, bool]]] = {
    "income": [
        ("Revenue", ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                     "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet",
                     "RevenuesNetOfInterestExpense"), "USD", True),   # 맨 끝은 은행 · 증권사의 순영업수익
        ("Cost of Revenue", ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"), "USD", False),
        ("Gross Profit", ("GrossProfit",), "USD", False),
        ("Research & Development", ("ResearchAndDevelopmentExpense",), "USD", False),
        ("SG&A", ("SellingGeneralAndAdministrativeExpense",), "USD", False),
        ("Operating Expenses", ("OperatingExpenses", "CostsAndExpenses"), "USD", False),
        ("Operating Income", ("OperatingIncomeLoss",), "USD", False),
        ("Interest Expense", ("InterestExpense", "InterestExpenseNonoperating"), "USD", False),
        ("Pretax Income", ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                           "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"), "USD", False),
        ("Income Tax", ("IncomeTaxExpenseBenefit",), "USD", False),
        ("Net Income", ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"), "USD", True),
        ("EPS (Basic)", ("EarningsPerShareBasic",), "USD/shares", False),
        ("EPS (Diluted)", ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"), "USD/shares", False),
        ("Shares (Basic)", ("WeightedAverageNumberOfSharesOutstandingBasic",), "shares", False),
        ("Shares (Diluted)", ("WeightedAverageNumberOfDilutedSharesOutstanding",), "shares", False),
    ],
    "balance": [
        ("Cash & Equivalents", ("CashAndCashEquivalentsAtCarryingValue",
                                "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"), "USD", False),
        ("Short-term Investments", ("ShortTermInvestments", "MarketableSecuritiesCurrent",
                                    "AvailableForSaleSecuritiesDebtSecuritiesCurrent"), "USD", False),
        ("Receivables", ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent"), "USD", False),
        ("Inventory", ("InventoryNet",), "USD", False),
        ("Total Current Assets", ("AssetsCurrent",), "USD", False),
        ("PP&E (Net)", ("PropertyPlantAndEquipmentNet",), "USD", False),
        ("Goodwill", ("Goodwill",), "USD", False),
        ("Total Assets", ("Assets",), "USD", True),
        ("Accounts Payable", ("AccountsPayableCurrent",), "USD", False),
        ("Total Current Liabilities", ("LiabilitiesCurrent",), "USD", False),
        ("Long-term Debt", ("LongTermDebtNoncurrent", "LongTermDebt"), "USD", False),
        ("Total Liabilities", ("Liabilities",), "USD", False),
        ("Retained Earnings", ("RetainedEarningsAccumulatedDeficit",), "USD", False),
        ("Total Equity", ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"), "USD", False),
        ("Total Liabilities & Equity", ("LiabilitiesAndStockholdersEquity",), "USD", True),
    ],
    "cash_flow": [
        ("Net Income", ("NetIncomeLoss", "ProfitLoss"), "USD", False),
        ("Depreciation & Amortization", ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                                         "DepreciationAmortizationAndAccretionNet"), "USD", False),
        ("Stock-based Compensation", ("ShareBasedCompensation",), "USD", False),
        ("Operating Cash Flow", ("NetCashProvidedByUsedInOperatingActivities",
                                 "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"), "USD", True),
        ("Capital Expenditure", ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"), "USD", False),
        ("Investing Cash Flow", ("NetCashProvidedByUsedInInvestingActivities",
                                 "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations"), "USD", False),
        ("Dividends Paid", ("PaymentsOfDividends", "PaymentsOfDividendsCommonStock"), "USD", False),
        ("Share Repurchases", ("PaymentsForRepurchaseOfCommonStock",), "USD", False),
        ("Financing Cash Flow", ("NetCashProvidedByUsedInFinancingActivities",
                                 "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations"), "USD", False),
    ],
}
#: 잔액(시점) 값인 재무제표 — 나머지는 흐름(기간) 값
INSTANT_STATEMENTS = {"balance"}
#: 소스에 없는 계산 계정 — (재무제표, 이름, 더할 계정, 뺄 계정). 맨 끝에 붙는다
DERIVED = [("cash_flow", "Free Cash Flow", "Operating Cash Flow", "Capital Expenditure")]

_tickers: dict[str, Any] = {"at": 0.0, "map": {}}


def headers() -> dict[str, str]:
    """SEC 가 요구하는 User-Agent (환경 변수 SEC_USER_AGENT 가 있으면 그것)."""
    return {"User-Agent": os.environ.get("SEC_USER_AGENT") or DEFAULT_USER_AGENT, "Accept": "application/json"}


def normalize_symbol(symbol: Any) -> str:
    """'aapl ' → 'AAPL', 'BRK.B' → 'BRK-B' (SEC 표기). CIK 숫자는 그대로."""
    return str(symbol or "").strip().upper().replace(".", "-")


def ticker_map(body: dict[str, Any]) -> dict[str, tuple[int, str]]:
    """company_tickers.json → {티커: (CIK, 회사 이름)}."""
    return {str(r["ticker"]).upper(): (int(r["cik_str"]), r.get("title") or "") for r in (body or {}).values()}


async def cik_for(symbol: str) -> tuple[int, str]:
    """티커(또는 CIK 숫자) → (CIK, 회사 이름). 티커 표는 하루 동안 프로세스에 둔다."""
    s = normalize_symbol(symbol)
    if s.isdigit():
        return int(s), ""
    if not _tickers["map"] or time.time() - _tickers["at"] > TICKERS_TTL:
        _tickers["map"] = ticker_map(await http.amake_json_request(TICKERS_URL, headers=headers(), timeout=30))
        _tickers["at"] = time.time()
    if s not in _tickers["map"]:
        raise NotFoundError(f"SEC 에 등록된 종목이 아닙니다: {symbol} (미국 상장 종목 티커를 넣어 주세요)")
    return _tickers["map"][s]


async def company_facts(symbol: str) -> dict[str, Any]:
    """종목 → companyfacts JSON. us-gaap 사실이 없으면(해외 기업 20-F 등) EmptyDataError."""
    cik, _ = await cik_for(symbol)
    try:
        body = await http.amake_json_request(FACTS_URL.format(cik=cik), headers=headers(), timeout=60)
    except HttpStatusError as e:
        if e.detail.get("upstream_status") == 404:
            raise EmptyDataError(f"{symbol}: SEC XBRL 재무 데이터가 없습니다.") from e
        raise
    if not (body or {}).get("facts", {}).get("us-gaap"):
        raise EmptyDataError(f"{symbol}: US GAAP 재무 데이터가 없습니다 (해외 기업 20-F 등은 지원하지 않습니다).")
    return body


def to_date(s: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def entries(facts: dict[str, Any], tag: str, unit: str) -> list[dict[str, Any]]:
    """태그 · 단위의 사실 중 10-K · 10-Q 것만."""
    items = facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get(unit, [])
    return [e for e in items if e.get("form") in FORMS and to_date(e.get("end")) and e.get("val") is not None]


def merge(group: list[dict[str, Any]]) -> dict[str, Any]:
    """같은 기간의 사실 여러 개 → 값은 가장 늦게 낸 것, 회계연도 · 분기 · 양식은 처음 낸 것."""
    by_filed = sorted(group, key=lambda e: str(e.get("filed") or ""))
    first, last = by_filed[0], by_filed[-1]
    return {"val": last["val"], "fy": first.get("fy"), "fp": first.get("fp"), "form": first.get("form"), "filed": last.get("filed"),
            "start": to_date(first.get("start")), "end": to_date(first["end"])}


def dedupe(items: list[dict[str, Any]], key) -> list[dict[str, Any]]:
    groups: dict[Any, list[dict[str, Any]]] = {}
    for e in items:
        groups.setdefault(key(e), []).append(e)
    return [merge(g) for g in groups.values()]


def days(e: dict[str, Any]) -> int:
    return (e["end"] - e["start"]).days if e.get("start") and e.get("end") else -1


def flow_values(items: list[dict[str, Any]], period: str, additive: bool) -> dict[date, dict[str, Any]]:
    """흐름 값 → {기간 끝: 사실}. 분기는 직접 보고한 3개월 값, 없으면 같은 시작일 누적 값의 차이 (additive 일 때만)."""
    facts = dedupe([e for e in items if e.get("start")], key=lambda e: (e["start"], e["end"]))
    lo, hi = ANNUAL_DAYS if period == "annual" else QUARTER_DAYS
    out = {f["end"]: f for f in facts if lo <= days(f) <= hi}
    if period == "annual" or not additive:
        return out
    by_start: dict[date, list[dict[str, Any]]] = {}
    for f in facts:
        by_start.setdefault(f["start"], []).append(f)
    for group in by_start.values():
        group.sort(key=lambda f: f["end"])
        for a, b in zip(group, group[1:]):
            if b["end"] in out or not (QUARTER_DAYS[0] <= (b["end"] - a["end"]).days <= QUARTER_DAYS[1]):
                continue
            fp = "Q4" if b.get("fp") == "FY" else b.get("fp")
            out[b["end"]] = {**b, "val": b["val"] - a["val"], "start": a["end"], "fp": fp}
    return out


def instant_values(items: list[dict[str, Any]], period: str) -> dict[date, dict[str, Any]]:
    """잔액 값 → {기간 끝: 사실}. 연간은 10-K 의 회계연도 말(fp FY)만."""
    if period == "annual":
        items = [e for e in items if str(e.get("form", "")).startswith("10-K") and e.get("fp") == "FY"]
    return {f["end"]: f for f in dedupe(items, key=lambda e: e["end"])}


def line_values(facts: dict[str, Any], statement: str, tags: tuple[str, ...], unit: str, period: str) -> dict[date, dict[str, Any]]:
    """계정 하나 → {기간 끝: 사실 + concept}. 기간마다 값이 있는 첫 태그."""
    out: dict[date, dict[str, Any]] = {}
    for tag in tags:
        items = entries(facts, tag, unit)
        values = instant_values(items, period) if statement in INSTANT_STATEMENTS else flow_values(items, period, unit == "USD")
        for end, f in values.items():
            out.setdefault(end, {**f, "concept": tag})
    return out


def fiscal_label(f: dict[str, Any], period: str) -> Optional[str]:
    """연간은 'FY', 분기는 사실의 fp ('Q1' …). 10-K 의 잔액은 'Q4'."""
    if period == "annual":
        return "FY"
    fp = f.get("fp")
    return "Q4" if fp == "FY" else fp


def statement_rows(facts: dict[str, Any], symbol: str, statement: str, period: str, limit: int,
                   with_statement: bool = False) -> list[dict[str, Any]]:
    """companyfacts → 재무제표 하나의 세로형 행. 순서 = 계정 순 → 기간 최근 순."""
    lines = [(name, unit, anchor, line_values(facts, statement, tags, unit, period)) for name, tags, unit, anchor in STATEMENTS[statement]]
    ends: set[date] = set()
    for _, _, anchor, values in lines:
        if anchor:
            ends |= set(values)
    periods = sorted(ends, reverse=True)[:limit]
    by_name = {name: values for name, _, _, values in lines}
    for stmt, name, plus, minus in DERIVED:
        if stmt == statement and plus in by_name and minus in by_name:
            derived = {end: {**f, "val": f["val"] - by_name[minus][end]["val"], "concept": "derived"}
                       for end, f in by_name[plus].items() if end in by_name[minus]}
            lines.append((name, "USD", False, derived))
    rows = []
    for name, unit, _, values in lines:
        for end in periods:
            f = values.get(end)
            if f is None:
                continue
            fy = f.get("fy")
            row = {"symbol": symbol, "period_ending": end.isoformat(), "line_item": name, "value": float(f["val"]),
                   "concept": f["concept"], "unit": unit, "fiscal_year": str(fy) if fy else None,
                   "fiscal_period": fiscal_label(f, period), "form": f.get("form"), "filed": f.get("filed")}
            if with_statement:
                row["statement"] = statement
            rows.append(row)
    return rows


def require_rows(rows: list[dict[str, Any]], symbol: str, what: str) -> list[dict[str, Any]]:
    """행이 없으면 EmptyDataError."""
    if not rows:
        raise EmptyDataError(f"{symbol}: SEC {what} 데이터가 없습니다.")
    return rows
