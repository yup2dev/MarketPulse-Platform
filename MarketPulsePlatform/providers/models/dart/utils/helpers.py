"""DART 도우미 — 종목 코드 → 고유번호 · 결산월 · 단일회사 전체 재무제표 받기 · 재무제표 세 개로 펴기.

공식 문서: https://opendart.fss.or.kr/guide/main.do
  고유번호   GET /api/corpCode.xml?crtfc_key=   → zip(CORPCODE.xml): <list><corp_code/><corp_name/><stock_code/>…</list>
  기업개황   GET /api/company.json?crtfc_key=&corp_code=   → {status, acc_mt(결산월), …}
  재무제표   GET /api/fnlttSinglAcntAll.json?crtfc_key=&corp_code=&bsns_year=&reprt_code=&fs_div=
             → {status, list: [{sj_div, account_id, account_nm, thstrm_amount, thstrm_add_amount,
                                frmtrm_amount, bfefrmtrm_amount, currency, rcept_no, …}]}
  보고서     11013 1분기 · 11012 반기 · 11014 3분기 · 11011 사업보고서.  fs_div  CFS 연결 · OFS 별도
  공시 목록  GET /api/list.json?crtfc_key=&corp_code=&bgn_de=&end_de=&pblntf_ty=&page_no=&page_count=(≤100)
             → {status, total_page, list: [{report_nm, rcept_no, flr_nm, rcept_dt, rm, …}]}
             pblntf_ty  A 정기 · B 주요사항 · C 발행 · D 지분 · E 기타 · F 외부감사 · I 거래소 · J 공정위
  상태       000 정상 · 013 데이터 없음 · 010/011/012/901 키 오류 · 020 호출 한도 · 그 밖은 오류.  키는 무료 (하루 2만 회)

재무제표 만들기 (statement_rows):
  · 계정은 account_id(IFRS · DART 표준 계정, 접두어 ifrs-full_ · ifrs_ · dart_ 무시)로 먼저, 없으면 계정명으로 찾는다.
    손익은 IS(손익계산서)를 먼저, 없으면 CIS(포괄손익계산서 — 한 장으로 내는 회사).
  · 연간: 사업보고서마다 당기 · 전기 · 전전기 값 — 같은 연도를 여러 보고서가 주면 최근 보고서 값(재작성 반영).
  · 분기 손익: 분 · 반기 보고서의 당기금액이 3개월 값. Q4 = 연간 − 3분기 누적.
    분기 현금흐름: 보고서 값이 누적이라 차이로 (Q2 = 반기 − 1분기 …, Q4 = 연간 − 3분기). 주당이익은 Q4 를 만들지 않는다.
  · 기간 끝: 결산월(acc_mt) 말이 회계연도 끝이고 bsns_year 는 그 끝이 든 해로 본다. 분기 끝은 거기서 9 · 6 · 3개월 앞.
  · 기간은 기준 계정(매출 · 순이익 · 자산총계 · 영업활동현금흐름)이 있는 기간 끝 중 최근 limit 개.
  · 연결(CFS)을 달라 했는데 하나도 없으면(자회사 없는 회사) 별도(OFS)로 다시 받는다.
"""
import asyncio
import calendar
import html
import io
import re
import time
import zipfile
from datetime import date
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import EmptyDataError, NotFoundError, RateLimitError, UnauthorizedError, UpstreamError

BASE_URL = "https://opendart.fss.or.kr/api"
CORP_CODE_URL = f"{BASE_URL}/corpCode.xml"
COMPANY_URL = f"{BASE_URL}/company.json"
STATEMENTS_URL = f"{BASE_URL}/fnlttSinglAcntAll.json"
LIST_URL = f"{BASE_URL}/list.json"
VIEWER_URL = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
CORPS_TTL = 24 * 60 * 60
CONCURRENCY = 4   # 한 번에 보내는 재무제표 요청 수
PAGE_SIZE = 100   # 공시 목록 한 쪽 (DART 최대)
MAX_PAGES = 5

PERIOD_CHOICES = ["annual", "quarter"]
FS_DIV_CHOICES = ["CFS", "OFS"]
STATEMENT_CHOICES = ["income", "balance", "cash_flow"]

#: 공시 유형 (pblntf_ty) → 이름
FILING_TYPES = {"A": "정기공시", "B": "주요사항보고", "C": "발행공시", "D": "지분공시", "E": "기타공시",
                "F": "외부감사관련", "G": "펀드공시", "H": "자산유동화", "I": "거래소공시", "J": "공정위공시"}
FILING_TYPE_CHOICES = list(FILING_TYPES)
#: 유형을 안 주면 — 지분공시(D: 임원 · 주요주주 주식 보고가 대부분)와 펀드 · 유동화 · 공정위는 뺀다
DEFAULT_FILING_TYPES = ["A", "B", "C", "E", "F", "I"]
PERIODIC_REPORTS = ("사업보고서", "반기보고서", "분기보고서")

ANNUAL = "11011"
#: 보고서 코드 → 회계 기간 (사업보고서 = FY)
REPORTS = {"11013": "Q1", "11012": "Q2", "11014": "Q3", ANNUAL: "FY"}
REPORT_NAMES = {"11013": "1분기보고서", "11012": "반기보고서", "11014": "3분기보고서", ANNUAL: "사업보고서"}
QUARTER_ORDER = ["11013", "11012", "11014", ANNUAL]

KEY_ERRORS = {"010", "011", "012", "901"}
NO_DATA = "013"
RATE_LIMITED = "020"

#: 재무제표 → 찾을 sj_div (앞이 먼저)
SJ_DIVS = {"income": ("IS", "CIS"), "balance": ("BS",), "cash_flow": ("CF",)}

FLOW, INSTANT, PER_SHARE, OUTFLOW = "flow", "instant", "per_share", "outflow"
#: 재무제표 → [(계정 이름, account_id 뒷부분 후보, 계정명 후보, 값 종류, 기준 계정?)]
#: 계정 이름은 SEC 와 같은 영어 표기 — 화면(차트 기본 계열 · 표)이 provider 를 바꿔도 같은 이름을 본다.
#: OUTFLOW = 지출(설비투자 · 배당 · 자사주) — 부호를 떼고 양수로.
STATEMENTS: dict[str, list[tuple[str, tuple[str, ...], tuple[str, ...], str, bool]]] = {
    "income": [
        ("Revenue", ("Revenue",), ("매출액", "수익(매출액)", "영업수익", "매출"), FLOW, True),
        ("Cost of Revenue", ("CostOfSales",), ("매출원가",), FLOW, False),
        ("Gross Profit", ("GrossProfit",), ("매출총이익",), FLOW, False),
        ("SG&A", ("TotalSellingGeneralAdministrativeExpenses", "SellingGeneralAndAdministrativeExpense"),
         ("판매비와관리비",), FLOW, False),
        ("Operating Income", ("OperatingIncomeLoss",), ("영업이익",), FLOW, False),
        ("Pretax Income", ("ProfitLossBeforeTax",), ("법인세비용차감전순이익", "법인세차감전순이익"), FLOW, False),
        ("Income Tax", ("IncomeTaxExpenseContinuingOperations",), ("법인세비용",), FLOW, False),
        ("Net Income", ("ProfitLoss",), ("당기순이익", "분기순이익", "반기순이익"), FLOW, True),
        ("Net Income (Parent)", ("ProfitLossAttributableToOwnersOfParent",), (), FLOW, False),
        ("EPS (Basic)", ("BasicEarningsLossPerShare",), ("기본주당이익",), PER_SHARE, False),
        ("EPS (Diluted)", ("DilutedEarningsLossPerShare",), ("희석주당이익",), PER_SHARE, False),
    ],
    "balance": [
        ("Cash & Equivalents", ("CashAndCashEquivalents",), ("현금및현금성자산",), INSTANT, False),
        ("Short-term Investments", ("ShortTermDepositsNotClassifiedAsCashEquivalents",), ("단기금융상품",), INSTANT, False),
        ("Receivables", ("ShortTermTradeReceivable", "TradeAndOtherCurrentReceivables", "CurrentTradeReceivables"),
         ("매출채권", "매출채권및기타채권"), INSTANT, False),
        ("Inventory", ("Inventories",), ("재고자산",), INSTANT, False),
        ("Total Current Assets", ("CurrentAssets",), ("유동자산",), INSTANT, False),
        ("PP&E (Net)", ("PropertyPlantAndEquipment",), ("유형자산",), INSTANT, False),
        ("Intangible Assets", ("IntangibleAssetsOtherThanGoodwill",), ("무형자산",), INSTANT, False),
        ("Total Assets", ("Assets",), ("자산총계",), INSTANT, True),
        ("Accounts Payable", ("ShortTermTradePayables", "TradeAndOtherCurrentPayables", "CurrentTradePayables"),
         ("매입채무", "매입채무및기타채무"), INSTANT, False),
        ("Short-term Borrowings", ("ShortTermBorrowings",), ("단기차입금",), INSTANT, False),
        ("Total Current Liabilities", ("CurrentLiabilities",), ("유동부채",), INSTANT, False),
        ("Long-term Borrowings", ("LongTermBorrowings", "LongtermBorrowings"), ("장기차입금",), INSTANT, False),
        ("Total Liabilities", ("Liabilities",), ("부채총계",), INSTANT, False),
        ("Retained Earnings", ("RetainedEarnings",), ("이익잉여금",), INSTANT, False),
        ("Total Equity", ("Equity",), ("자본총계",), INSTANT, False),
        ("Total Liabilities & Equity", ("EquityAndLiabilities",), ("부채와자본총계", "자본과부채총계"), INSTANT, False),
    ],
    "cash_flow": [
        ("Net Income", ("ProfitLoss",), ("당기순이익", "분기순이익", "반기순이익"), FLOW, False),
        ("Operating Cash Flow", ("CashFlowsFromUsedInOperatingActivities",),
         ("영업활동현금흐름", "영업활동으로인한현금흐름"), FLOW, True),
        ("Capital Expenditure", ("PurchaseOfPropertyPlantAndEquipment",), ("유형자산의취득",), OUTFLOW, False),
        ("Investing Cash Flow", ("CashFlowsFromUsedInInvestingActivities",),
         ("투자활동현금흐름", "투자활동으로인한현금흐름"), FLOW, False),
        ("Dividends Paid", ("DividendsPaidClassifiedAsFinancingActivities",), ("배당금지급", "배당금의지급"), OUTFLOW, False),
        ("Share Repurchases", ("PaymentsToAcquireOrRedeemEntitysShares",), ("자기주식의취득",), OUTFLOW, False),
        ("Financing Cash Flow", ("CashFlowsFromUsedInFinancingActivities",),
         ("재무활동현금흐름", "재무활동으로인한현금흐름"), FLOW, False),
    ],
}
#: 계산 계정 — (재무제표, 이름, 더할 계정, 뺄 계정)
DERIVED = [("cash_flow", "Free Cash Flow", "Operating Cash Flow", "Capital Expenditure")]

_corps: dict[str, Any] = {"at": 0.0, "map": {}}   # 종목 코드 → (고유번호, 회사명) — 하루 동안
_corps_lock = asyncio.Lock()                        # 동시에 들어온 요청은 한 번만 받아 읽는다
#: corpCode.xml 의 <list> — 12만 개 중 종목 코드가 있는(상장) 4천여 개만 고른다. 트리를 만들지 않는다
#: (ElementTree 로 30MB 를 읽으면 작은 서버에서 50초 넘게 걸려 nginx 가 504 를 낸다)
LIST_RE = re.compile(rb"<list>(.*?)</list>", re.S)
TAG_RE = re.compile(rb"<(corp_code|corp_name|stock_code)>([^<]*)</\1>")
LISTED_RE = re.compile(rb"<stock_code>\s*[0-9A-Z]{6}\s*</stock_code>")
_months: dict[str, int] = {}                        # 고유번호 → 결산월


# ── 요청 · 응답 ─────────────────────────────────────────────
def normalize_symbol(symbol: str) -> str:
    """'005930' · '005930.KS' · 'A005930' → '005930'. 6자리 종목 코드가 아니면 NotFoundError."""
    text = str(symbol or "").strip().upper()
    text = re.sub(r"\.(KS|KQ|KRX)$", "", text)
    if re.fullmatch(r"A\d{6}", text):
        text = text[1:]
    if not re.fullmatch(r"\d{6}", text):
        raise NotFoundError(f"{symbol}: DART 는 국내 상장사 종목 코드(6자리)만 찾습니다.")
    return text


def check_status(body: dict[str, Any]) -> list[dict[str, Any]]:
    """DART 응답 → list. 013(데이터 없음)은 [], 키 오류는 UnauthorizedError, 한도는 RateLimitError."""
    status = str(body.get("status", ""))
    message = body.get("message") or ""
    if status == "000":
        return body.get("list") or []
    if status == NO_DATA:
        return []
    if status in KEY_ERRORS:
        raise UnauthorizedError(f"DART 키 오류 ({status}): {message}")
    if status == RATE_LIMITED:
        raise RateLimitError(f"DART 호출 한도 ({status}): {message}")
    raise UpstreamError(f"DART 오류 ({status or '응답 없음'}): {message}")


def parse_corp_codes(data: bytes) -> dict[str, tuple[str, str]]:
    """corpCode.xml zip → {종목 코드: (고유번호, 회사명)} — 상장사(종목 코드가 있는 것)만. zip 이 아니면 상태를 읽어 오류로."""
    if not data.startswith(b"PK"):
        text = data.decode("utf-8", errors="replace")
        status = re.search(r"<status>(\d+)</status>|\"status\"\s*:\s*\"(\d+)\"", text)
        message = re.search(r"<message>(.*?)</message>|\"message\"\s*:\s*\"(.*?)\"", text)
        check_status({"status": next((g for g in status.groups() if g), "") if status else "",
                      "message": next((g for g in message.groups() if g), "") if message else text[:200]})
        raise UpstreamError("DART 고유번호 목록이 zip 이 아닙니다.")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml = zf.read(zf.namelist()[0])
    out: dict[str, tuple[str, str]] = {}
    for block in LIST_RE.finditer(xml):
        body = block.group(1)
        if not LISTED_RE.search(body):
            continue
        tags = {k: v.strip().decode("utf-8", errors="replace") for k, v in TAG_RE.findall(body)}
        if tags.get(b"corp_code"):
            out[tags[b"stock_code"]] = (tags[b"corp_code"], html.unescape(tags.get(b"corp_name", "")))
    return out


async def corp_for(stock_code: str, api_key: str) -> tuple[str, str]:
    """종목 코드 → (고유번호, 회사명). 목록은 하루 동안 프로세스에 둔다. 없는 종목은 NotFoundError."""
    if not _corps["map"] or time.time() - _corps["at"] > CORPS_TTL:
        async with _corps_lock:
            if not _corps["map"] or time.time() - _corps["at"] > CORPS_TTL:    # 기다리는 동안 다른 요청이 채웠을 수 있다
                data = await http.amake_bytes_request(CORP_CODE_URL, params={"crtfc_key": api_key}, timeout=120)
                _corps["map"] = await asyncio.to_thread(parse_corp_codes, data)    # 읽는 동안 다른 요청을 막지 않는다
                _corps["at"] = time.time()
    corp = _corps["map"].get(stock_code)
    if corp is None:
        raise NotFoundError(f"{stock_code}: DART 에 없는 종목 코드입니다.")
    return corp


async def fiscal_month(corp_code: str, api_key: str) -> int:
    """회사의 결산월 (기업개황 acc_mt). 모르면 12."""
    if corp_code not in _months:
        body = await http.amake_json_request(COMPANY_URL, params={"crtfc_key": api_key, "corp_code": corp_code}, timeout=20)
        check_status({**body, "list": []})
        try:
            _months[corp_code] = int(body.get("acc_mt") or 12)
        except ValueError:
            _months[corp_code] = 12
    return _months[corp_code]


def report_keys(period: str, limit: int, today: Optional[date] = None) -> list[tuple[int, str]]:
    """받을 (사업연도, 보고서 코드) — 올해부터 거꾸로. 아직 안 낸 보고서는 013 으로 빈다."""
    year = (today or date.today()).year
    if period == "annual":
        return [(y, ANNUAL) for y in range(year, year - limit - 1, -1)]
    years = -(-limit // 4) + 1
    return [(y, code) for y in range(year, year - years, -1) for code in QUARTER_ORDER]


async def fetch_reports(corp_code: str, api_key: str, keys: list[tuple[int, str]], fs_div: str) -> dict[tuple[int, str], list[dict[str, Any]]]:
    """(사업연도, 보고서) 마다 전체 재무제표 — 한 번에 CONCURRENCY 개씩."""
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(year: int, code: str) -> list[dict[str, Any]]:
        async with gate:
            body = await http.amake_json_request(STATEMENTS_URL, params={
                "crtfc_key": api_key, "corp_code": corp_code, "bsns_year": str(year), "reprt_code": code, "fs_div": fs_div,
            }, timeout=30)
        return check_status(body)

    lists = await asyncio.gather(*(one(y, c) for y, c in keys))
    return {k: v for k, v in zip(keys, lists) if v}


# ── 값 ──────────────────────────────────────────────────────
def amount(text: Any) -> Optional[float]:
    """'1,234' · '-5' · '' → 1234.0 · -5.0 · None."""
    s = str(text if text is not None else "").replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _name_key(name: str) -> str:
    """계정명 비교용 — 괄호 안 · 빈칸 · 번호(Ⅰ. 1.) · 가운뎃점을 뺀다."""
    return re.sub(r"\(.*?\)|[\s.·ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ0-9]", "", name or "")


def _id_key(account_id: str) -> str:
    """'ifrs-full_Revenue' · 'dart_OperatingIncomeLoss' → 'Revenue' · 'OperatingIncomeLoss'."""
    return (account_id or "").split("_", 1)[-1]


def find_item(items: list[dict[str, Any]], sj_divs: tuple[str, ...], ids: tuple[str, ...], names: tuple[str, ...]) -> Optional[dict[str, Any]]:
    """보고서 한 장에서 계정 한 줄 — sj_div 순서대로, account_id 후보 먼저, 없으면 계정명."""
    wanted = {_name_key(n) for n in names}
    for sj in sj_divs:
        rows = [r for r in items if r.get("sj_div") == sj]
        for want in ids:
            hit = next((r for r in rows if _id_key(r.get("account_id", "")) == want), None)
            if hit is not None:
                return hit
        hit = next((r for r in rows if _name_key(r.get("account_nm", "")) in wanted), None)
        if hit is not None:
            return hit
    return None


def period_end(year: int, fy_month: int, quarter: str) -> date:
    """사업연도 · 결산월 · 기간(Q1 … FY) → 기간 끝 날짜."""
    back = {"Q1": 9, "Q2": 6, "Q3": 3, "Q4": 0, "FY": 0}[quarter]
    months = year * 12 + (fy_month - 1) - back
    y, m = divmod(months, 12)
    return date(y, m + 1, calendar.monthrange(y, m + 1)[1])


def _fact(item: dict[str, Any], value: float, year: int, quarter: str, code: str) -> dict[str, Any]:
    return {"val": value, "fy": year, "fp": quarter, "report": REPORT_NAMES[code], "rcept_no": item.get("rcept_no"),
            "account_id": item.get("account_id"), "account_name": item.get("account_nm"), "currency": item.get("currency")}


def annual_values(reports: dict[tuple[int, str], list[dict[str, Any]]], statement: str, line: tuple, fy_month: int) -> dict[date, dict[str, Any]]:
    """사업보고서마다 당기 · 전기 · 전전기 — 최근 보고서 값이 먼저 자리를 잡는다."""
    _, ids, names, kind, _ = line
    out: dict[date, dict[str, Any]] = {}
    for (year, code) in sorted(reports, reverse=True):
        if code != ANNUAL:
            continue
        item = find_item(reports[(year, code)], SJ_DIVS[statement], ids, names)
        if item is None:
            continue
        for back, field in enumerate(("thstrm_amount", "frmtrm_amount", "bfefrmtrm_amount")):
            v = amount(item.get(field))
            if v is not None:
                out.setdefault(period_end(year - back, fy_month, "FY"), _fact(item, abs(v) if kind == OUTFLOW else v, year - back, "FY", code))
    return out


def quarter_values(reports: dict[tuple[int, str], list[dict[str, Any]]], statement: str, line: tuple, fy_month: int) -> dict[date, dict[str, Any]]:
    """분기 값 — 손익은 3개월 값(Q4 = 연간 − 3분기 누적), 현금흐름은 누적의 차이, 재무상태는 기간 말 값."""
    _, ids, names, kind, _ = line
    years = sorted({y for y, _ in reports})
    out: dict[date, dict[str, Any]] = {}
    for year in years:
        got = {code: find_item(reports.get((year, code), []), SJ_DIVS[statement], ids, names) for code in QUARTER_ORDER}
        cum: dict[str, Optional[float]] = {}   # 보고서 → 누적 값
        three: dict[str, Optional[float]] = {}  # 손익 — 보고서 → 3개월 값 (3분기 누적이 없을 때 Q4 = 연간 − 셋의 합)
        for code in QUARTER_ORDER:
            item = got[code]
            quarter = "Q4" if code == ANNUAL else REPORTS[code]   # 분기로 볼 때 사업보고서는 4분기
            if item is None:
                cum[code] = None
                continue
            this = amount(item.get("thstrm_amount"))
            if statement == "balance":
                if this is not None:
                    out[period_end(year, fy_month, quarter)] = _fact(item, this, year, quarter, code)
                continue
            if statement == "income":
                # 손익: 분 · 반기 당기금액 = 3개월, 누적은 thstrm_add_amount (1분기는 같다)
                cum[code] = this if code in ("11013", ANNUAL) else amount(item.get("thstrm_add_amount"))
                if code == ANNUAL:
                    prev = cum.get("11014")
                    if prev is None and all(three.get(c) is not None for c in QUARTER_ORDER[:3]):
                        prev = sum(three[c] for c in QUARTER_ORDER[:3])
                    if kind == PER_SHARE or this is None or prev is None:
                        continue
                    value = this - prev
                else:
                    three[code] = this
                    value = this
            else:
                # 현금흐름: 보고서 값이 그해 누적 — 앞 보고서 누적과의 차이
                cum[code] = this
                i = QUARTER_ORDER.index(code)
                if i == 0:
                    value = this
                else:
                    prev = cum.get(QUARTER_ORDER[i - 1])
                    if this is None or prev is None:
                        continue
                    value = this - prev
            if value is None:
                continue
            out[period_end(year, fy_month, quarter)] = _fact(item, abs(value) if kind == OUTFLOW else value, year, quarter, code)
    return out


def statement_rows(reports: dict[tuple[int, str], list[dict[str, Any]]], symbol: str, statement: str, period: str, limit: int,
                   fy_month: int, fs_div: str, with_statement: bool = False) -> list[dict[str, Any]]:
    """보고서들 → 재무제표 하나의 세로형 행. 순서 = 계정 순 → 기간 최근 순."""
    values_of = annual_values if period == "annual" else quarter_values
    lines = [(line[0], line[3], line[4], values_of(reports, statement, line, fy_month)) for line in STATEMENTS[statement]]
    ends: set[date] = set()
    for _, _, anchor, values in lines:
        if anchor:
            ends |= set(values)
    periods = sorted(ends, reverse=True)[:limit]
    by_name = {name: values for name, _, _, values in lines}
    for stmt, name, plus, minus in DERIVED:
        if stmt == statement and plus in by_name and minus in by_name:
            derived = {end: {**f, "val": f["val"] - by_name[minus][end]["val"], "account_id": "derived", "account_name": None}
                       for end, f in by_name[plus].items() if end in by_name[minus]}
            lines.append((name, FLOW, False, derived))
    rows = []
    for name, kind, _, values in lines:
        for end in periods:
            f = values.get(end)
            if f is None:
                continue
            currency = f.get("currency") or "KRW"
            row = {"symbol": symbol, "period_ending": end.isoformat(), "line_item": name, "value": float(f["val"]),
                   "account_id": f["account_id"], "account_name": f["account_name"],
                   "unit": f"{currency}/shares" if kind == PER_SHARE else currency,
                   "fiscal_year": str(f["fy"]), "fiscal_period": f["fp"], "report": f["report"],
                   "rcept_no": f["rcept_no"], "fs_div": fs_div}
            if with_statement:
                row["statement"] = statement
            rows.append(row)
    return rows


async def load_reports(symbol: str, api_key: str, period: str, limit: int, fs_div: str) -> tuple[dict, int, str]:
    """종목 → (보고서들, 결산월, 실제 fs_div). 연결이 하나도 없으면 별도로 다시."""
    corp_code, _ = await corp_for(symbol, api_key)
    fy_month = await fiscal_month(corp_code, api_key)
    keys = report_keys(period, limit)
    reports = await fetch_reports(corp_code, api_key, keys, fs_div)
    if not reports and fs_div == "CFS":
        fs_div = "OFS"
        reports = await fetch_reports(corp_code, api_key, keys, fs_div)
    return reports, fy_month, fs_div


def require_rows(rows: list[dict[str, Any]], symbol: str, what: str) -> list[dict[str, Any]]:
    """행이 없으면 EmptyDataError."""
    if not rows:
        raise EmptyDataError(f"{symbol}: DART {what} 데이터가 없습니다.")
    return rows


# ── 공시 목록 ───────────────────────────────────────────────
def filing_types(form_type: Optional[str]) -> list[str]:
    """'A,B' → ['A', 'B']. DART 공시 유형이 아닌 값(10-K 같은 SEC 서식)은 버린다 — 하나도 없으면 기본 유형."""
    parts = [p.strip().upper() for p in str(form_type or "").split(",")]
    return [p for p in parts if p in FILING_TYPES] or list(DEFAULT_FILING_TYPES)


def report_kind(report_nm: str) -> str:
    """'[기재정정]사업보고서 (2024.12)' → '사업보고서'. 앞 꼬리표 · 뒤 기준월을 뗀다."""
    text = re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", report_nm or "")
    return re.sub(r"\s*\([^)]*\)\s*$", "", text).strip()


def filing_row(item: dict[str, Any], symbol: str) -> Optional[dict[str, Any]]:
    """list.json 한 줄 → CompanyFilings 행. 날짜가 없으면 None."""
    d = str(item.get("rcept_dt") or "")
    if not re.fullmatch(r"\d{8}", d):
        return None
    kind = report_kind(item.get("report_nm", ""))
    return {"symbol": symbol, "filing_date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "form_type": kind,
            "title": (item.get("report_nm") or "").strip(), "url": VIEWER_URL.format(rcept_no=item.get("rcept_no")),
            "rcept_no": item.get("rcept_no"), "filer": item.get("flr_nm"), "remark": item.get("rm") or None,
            "periodic": kind in PERIODIC_REPORTS, "corp_name": item.get("corp_name")}


async def fetch_filings(corp_code: str, api_key: str, start: date, end: date, types: list[str], limit: int) -> list[dict[str, Any]]:
    """기간 · 유형의 공시 — 유형마다 쪽을 넘겨 모아 최근 순 limit 개."""
    out: list[dict[str, Any]] = []
    for kind in types:
        for page in range(1, MAX_PAGES + 1):
            params = {"crtfc_key": api_key, "corp_code": corp_code, "bgn_de": start.strftime("%Y%m%d"),
                      "end_de": end.strftime("%Y%m%d"), "pblntf_ty": kind, "page_no": str(page), "page_count": str(PAGE_SIZE)}
            body = await http.amake_json_request(LIST_URL, params=params, timeout=20)
            items = check_status(body)
            out += items
            if len(items) < PAGE_SIZE or page >= int(body.get("total_page") or 1) or len(out) >= limit * len(types):
                break
    out.sort(key=lambda i: (str(i.get("rcept_dt") or ""), str(i.get("rcept_no") or "")), reverse=True)
    return out[:limit]
