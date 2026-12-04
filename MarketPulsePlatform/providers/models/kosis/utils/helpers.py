"""KOSIS 도우미 — 상수 · 지표별 코드 맵 · 파라미터 · 시점 · 값 · symbol, 그리고 KOSIS HTTP 한 곳.

    fetch_rows(query, credentials)            HTTP 만 (원본 행 목록 — 오류 코드는 예외로). KOSIS 로 요청을 보내는 곳은 여기 하나다.
    to_series_rows(query, rows)               원본 행 → (표준 칸 dict 목록, 통계표 metadata) — 시점순 · 콤마 제거 · 통계부호는 None
    fetch_table(table, query, credentials, …) 지표 fetcher 의 받아 오기 — 고정 통계표 + 코드로 한 번 (증감률용 1년 앞부터)
범용 Series fetcher 와 지표 fetcher 가 모두 이것을 쓴다 — fetcher 가 다른 fetcher 를 부르지 않는다.
항목 · 분류 코드를 '+' 로 이으면 여러 계열을 요청 한 번에 받는다.

공식 문서: https://kosis.kr/openapi/devGuide/devGuide_0201List.do (통계자료),
          개발가이드 PDF 1.4절 '에러메시지' (오류 코드표)
"""
import asyncio
import logging
import weakref
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import RateLimitError, UnauthorizedError, UpstreamError, require_key

log = logging.getLogger(__name__)

PARAM_DATA_URL = "https://kosis.kr/openapi/Param/statisticsParameterData.do"

#: 수록주기 (prdSe) — 이 provider 가 다루는 것만
PRD_SE_CHOICES = ["M", "Q", "Y"]

#: 개발가이드 1.4.2 오류메시지 유형
ERRORS: dict[str, str] = {
    "10": "인증키 누락",
    "11": "인증키 기간만료",
    "20": "필수요청변수 누락",
    "21": "잘못된 요청변수",
    "30": "조회결과 없음",
    "31": "조회결과 초과",
    "40": "호출가능건수 제한 (분당 200건)",
    "41": "호출가능 ROW 수 제한",
    "42": "사용자별 이용 제한",
    "50": "서버오류",
}
NO_DATA = "30"
KEY_ERRORS = ("10", "11")
RATE_ERRORS = ("40",)


# ── 지표별 코드 맵 ─────────────────────────────────────────

#: 산업 → KSIC 코드. 광공업생산지수(DT_1F02001, 분류2) · 가동률지수(DT_1F32001, 분류1) 공통
INDUSTRY_CATEGORIES: dict[str, str] = {
    "manufacturing": "C",            # 제조업
    "semiconductor": "C261",         # 반도체 제조업
    "electronic_components": "C262", # 전자 부품 제조업
    "battery": "C282",               # 일차전지 및 축전지 제조업
    "automobile": "C301",            # 자동차용 엔진 및 자동차 제조업
    "auto_parts": "C303",            # 자동차 신품 부품 제조업
    "shipbuilding": "C311",          # 선박 및 보트 건조업
    "steel": "C241",                 # 1차 철강 제조업
    "chemicals": "C20",              # 화학 물질 및 화학제품 제조업
    "petroleum": "C192",             # 석유 정제품 제조업
}

#: 광공업생산지수 — 국가데이터처 101 / DT_1F02001 (분류1 = 시도, 분류2 = 산업)
MINING_MANUFACTURING_TABLE = ("101", "DT_1F02001")
MINING_MANUFACTURING_REGION = "00"   # 전국
#: measure → 항목 코드 (원지수, 계절조정)
MINING_MANUFACTURING_MEASURES: dict[str, tuple[str, str]] = {
    "production": ("T10", "T20"),    # 생산지수
    "shipment": ("T11", "T21"),      # 생산자제품 출하지수
    "inventory": ("T12", "T22"),     # 생산자제품 재고지수 (선박은 없음)
}

#: 가동률지수 — 국가데이터처 101 / DT_1F32001 (분류1 = 산업)
CAPACITY_UTILIZATION_TABLE = ("101", "DT_1F32001")
#: measure → 항목 코드 (원지수, 계절조정). 생산능력지수는 계절조정이 없다
CAPACITY_UTILIZATION_MEASURES: dict[str, tuple[str, str]] = {
    "utilization": ("T20", "T30"),   # 가동률지수
    "capacity": ("T10", "T10"),      # 생산능력지수
}

#: IT산업별 수출 — 과학기술정보통신부 127 / DT_092_115_2009_S023 (월간, 단위 달러)
ICT_EXPORTS_TABLE = ("127", "DT_092_115_2009_S023")
ICT_EXPORTS_ITEM = "13103131003T1"
ICT_EXPORTS_PREFIX = "13102131003A."   # 분류 코드 앞에 붙는 표 고유 접두사
ICT_EXPORTS_CATEGORIES: dict[str, str] = {
    "ict_total": "AF10000000",            # 정보통신방송기기 합계
    "semiconductor": "AF11100000",        # 반도체
    "memory": "AF11111000",               # 메모리반도체
    "dram": "AF11111100",                 # DRAM
    "flash": "AF11111300",                # Flash 메모리
    "system_semiconductor": "AF11112000", # 시스템반도체
    "display": "AF11200000",              # 평판디스플레이
    "mobile_phone": "AF13121110",         # 휴대단말기(완제품)
    "computer": "AF12000000",             # 컴퓨터 및 주변기기
    "battery": "AF15542100",              # 축전지
}

#: 품목별 수출입 (SITC) — 한국무역협회 360 / DT_1R11001_FRM101 (원 단위 천달러)
PRODUCT_TRADE_TABLE = ("360", "DT_1R11001_FRM101")
PRODUCT_TRADE_PREFIX = "13102112831A."
PRODUCT_TRADE_UNIT_SCALE = 1000   # 천달러 → 달러
PRODUCT_TRADE_FLOWS: dict[str, str] = {
    "export": "13103112831T1",   # 수출액
    "import": "13103112831T2",   # 수입액
}
PRODUCT_TRADE_CATEGORIES: dict[str, str] = {
    "total": "A",                    # 총액
    "passenger_car": "781",          # 승용자동차 및 기타의 차량
    "truck": "782",                  # 화물자동차 및 특수목적차량
    "ship": "793",                   # 선박 보트 및 부유구조물
    "battery": "77812",              # 축전지
    "battery_parts": "77819",        # 축전지의 부분품
    "memory": "77644",               # 메모리
    "semiconductor_device": "7763",  # 다이오드 · 트랜지스터 등 반도체 디바이스
    "tire_passenger": "6251",        # 승용자동차용 공기타이어
    "tire_truck": "6252",            # 버스 및 화물차용 공기타이어
}


# ── 파라미터 ───────────────────────────────────────────────

def check_prd_se(v: Any) -> str:
    """수록주기 정규화 (대소문자 무관). QueryParams field_validator 에서 쓴다."""
    p = str(v or "M").upper()
    if p not in PRD_SE_CHOICES:
        raise ValueError(f"Invalid prd_se: {v}. Available: {', '.join(PRD_SE_CHOICES)}")
    return p


def check_choice(name: str, v: Any, choices: dict[str, Any], default: str) -> str:
    """measure · flow 같은 단일 선택값 검증."""
    s = str(v or default).lower()
    if s not in choices:
        raise ValueError(f"Invalid {name}: {v}. Available: {', '.join(choices)}")
    return s


def check_categories(v: Any, choices: dict[str, str]) -> str:
    """'semiconductor,battery' · 'all' 검증 → 쉼표로 이은 category 키. 모르는 키는 오류."""
    raw = [c.strip().lower() for c in str(v or "").split(",") if c.strip()]
    if not raw or raw == ["all"]:
        return ",".join(choices)
    unknown = [c for c in raw if c not in choices]
    if unknown:
        raise ValueError(f"Invalid category: {', '.join(unknown)}. Available: {', '.join(choices)}")
    return ",".join(raw)


def join_codes(categories: str, choices: dict[str, str], prefix: str = "") -> str:
    """검증된 category 키들 → KOSIS 분류 코드 ('+' 로 이으면 요청 한 번에 받는다)."""
    return "+".join(prefix + choices[c] for c in categories.split(","))


def default_range(params: dict[str, Any], years: int = 10) -> dict[str, Any]:
    """기간을 안 주면 최근 N년 (KOSIS 는 시점을 안 주면 최신 1개만 준다)."""
    values = dict(params)
    today = date.today()
    if not values.get("start_date"):
        values["start_date"] = date(today.year - years, 1, 1)
    if not values.get("end_date"):
        values["end_date"] = today
    return values


# ── 시점 ──────────────────────────────────────────────────

def to_period(d: date, prd_se: str) -> str:
    """날짜 → KOSIS 시점 문자열. M: YYYYMM · Q: YYYYQQ(01~04) · Y: YYYY."""
    p = prd_se.upper()
    if p == "M":
        return d.strftime("%Y%m")
    if p == "Q":
        return f"{d.year}{(d.month - 1) // 3 + 1:02d}"
    if p == "Y":
        return str(d.year)
    raise ValueError(f"Invalid prd_se: {prd_se}. Available: {', '.join(PRD_SE_CHOICES)}")


def from_period(prd_de: Any, prd_se: str) -> Optional[date]:
    """KOSIS 수록시점(PRD_DE) → 기간 첫날. 분기 '202402' 는 2024-04-01."""
    s = str(prd_de or "").strip()
    p = (prd_se or "").upper()
    try:
        if p == "M" and len(s) == 6:
            return date(int(s[:4]), int(s[4:]), 1)
        if p == "Q" and len(s) == 6:
            return date(int(s[:4]), (int(s[4:]) - 1) * 3 + 1, 1)
        if p == "Y" and len(s) >= 4:
            return date(int(s[:4]), 1, 1)
    except ValueError:
        return None
    return None


def shift_month(d: date, months: int) -> date:
    """d 가 속한 달의 첫날을 months 개월 이동."""
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, 1)


def lookback_start(start: Optional[date]) -> Optional[date]:
    """증감률용으로 1년 앞부터 받는다 — 요청 첫 시점의 yoy 가 비지 않게. 결과는 trim_before 로 자른다."""
    return shift_month(start, -12) if start else None


def trim_before(rows: list[dict[str, Any]], start: Optional[date]) -> list[dict[str, Any]]:
    """lookback 으로 더 받은 앞부분을 잘라 요청 기간만 남긴다 (start 가 속한 기간부터)."""
    if not start:
        return rows
    first = date(start.year, start.month, 1)
    return [r for r in rows if r["date"] >= first]


# ── 값 ────────────────────────────────────────────────────

def to_float(v: Any) -> Optional[float]:
    """DT(수치값, 문자열) → float. 콤마 제거, 통계부호('-', 'x' 등)는 None."""
    if v in (None, ""):
        return None
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def to_unit(v: Any) -> Optional[str]:
    """UNIT_NM 정규화 — KOSIS 는 전각 기호를 섞어 준다 ('2020＝100' → '2020=100')."""
    s = str(v or "").strip().replace("＝", "=").replace("％", "%")
    return s or None


_STEP_MONTHS = {"M": 1, "Q": 3, "Y": 12}   # 직전 기간이 몇 달 전인가


def pct_change(now: Optional[float], before: Optional[float]) -> Optional[float]:
    """증감률(%). 어느 한쪽이 없거나 0이면 None."""
    if now is None or not before:
        return None
    return round((now / before - 1) * 100, 2)


def add_changes(rows: list[dict[str, Any]], prd_se: str, key: str = "category") -> list[dict[str, Any]]:
    """같은 key(category) 안에서 yoy(1년 전 같은 시점) · mom(직전 시점) 증감률(%) 을 붙인다.

    시점을 날짜로 찾는다 — 중간에 빠진 달이 있어도 엉뚱한 달과 비교하지 않는다(없으면 None).
    rows 는 date · value · key 를 가진 dict. 시점 · key 순으로 정렬해 돌려준다.
    """
    step = _STEP_MONTHS[prd_se.upper()]
    by_key: dict[Any, dict[date, Optional[float]]] = {}
    for r in rows:
        by_key.setdefault(r.get(key), {})[r["date"]] = r.get("value")
    for r in rows:
        values = by_key[r.get(key)]
        r["yoy"] = pct_change(r.get("value"), values.get(shift_month(r["date"], -12)))
        r["mom"] = pct_change(r.get("value"), values.get(shift_month(r["date"], -step)))
    return sorted(rows, key=lambda r: (r["date"], str(r.get(key))))


def indicator_rows(
    rows: list[dict[str, Any]],
    categories: dict[str, str],
    *,
    prd_se: str,
    start: Optional[date],
    level: str = "category_id",
    prefix: str = "",
    scale: float = 1,
    extra: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """지표 fetcher 의 서버 계산 — 분류 코드 → category 키, yoy · mom 증감률, 요청 기간만 남기기.

    level  고른 분류가 응답의 어느 칸에 오는가 (분류1 category_id · 분류2 category2_id)
    prefix 응답 분류 코드 앞에 붙는 표 고유 접두사 · scale 값 단위 환산 · extra 행마다 덧붙이거나 덮어쓸 칸
    """
    key_of = {prefix + code: key for key, code in categories.items()}
    out = []
    for d in rows:
        key = key_of.get(d.get(level))
        if key is None:
            continue
        value = d.get("value")
        out.append({
            "date": d["date"],
            "value": value * scale if value is not None and scale != 1 else value,
            "category": key,
            "category_id": categories[key],
            "category_name": d.get(level.replace("_id", "_name")),
            "item_id": d.get("item_id"),
            "item_name": d.get("item_name"),
            "unit": d.get("unit"),
            **(extra or {}),
        })
    return trim_before(add_changes(out, prd_se), start)


# ── HTTP (KOSIS 로 요청을 보내는 곳은 여기 하나) ───────────────
#: KOSIS 제한: 분당 200건 (오류코드 40). 같은 요청은 서버 캐시가 흡수하고, 이건 캐시가 비었을 때 몰리는 요청의 완충 —
#: 동시 2건, 슬롯마다 0.3초 점유. 이벤트 루프마다 따로 만든다 (루프가 다른 세마포어를 쓰면 오류).
CONCURRENCY = 2
SLOT_SECONDS = 0.3
_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _semaphores.get(loop)
    if sem is None:
        sem = _semaphores[loop] = asyncio.Semaphore(CONCURRENCY)
    return sem


async def fetch_rows(query: Any, credentials: Optional[dict[str, str]]) -> list[dict[str, Any]]:
    """요청 한 번. 정상 = 행 배열, 오류 = 최상위 {err, errMsg}."""
    params: dict[str, Any] = {
        "method": "getList",
        "apiKey": require_key(credentials, "kosis"),
        "orgId": query.org_id,
        "tblId": query.tbl_id,
        "itmId": query.itm_id,
        "objL1": query.obj_l1,
        "objL2": query.obj_l2 or "",
        "objL3": query.obj_l3 or "",
        "prdSe": query.prd_se,
        "format": "json",
        "jsonVD": "Y",
    }
    if query.start_date:
        params["startPrdDe"] = to_period(query.start_date, query.prd_se)
    if query.end_date:
        params["endPrdDe"] = to_period(query.end_date, query.prd_se)

    log.debug("[KOSIS] %s/%s itm=%s obj=%s|%s", query.org_id, query.tbl_id, query.itm_id, query.obj_l1, query.obj_l2)
    async with _semaphore():
        data = await http.amake_json_request(PARAM_DATA_URL, params=params, timeout=30)
        await asyncio.sleep(SLOT_SECONDS)   # 슬롯 점유 중 최소 간격 (분당 200건 제한)

    if isinstance(data, dict):
        code = str(data.get("err", ""))
        if code == NO_DATA:
            return []
        msg = data.get("errMsg") or ERRORS.get(code, "unknown error")
        log.warning("[KOSIS] API 오류 %s (%s/%s): %s", code, query.org_id, query.tbl_id, msg)
        if code in KEY_ERRORS:
            raise UnauthorizedError(f"KOSIS 키 오류 {code}: {msg}")
        if code in RATE_ERRORS:
            raise RateLimitError(f"KOSIS 호출 한도 {code}: {msg}")
        raise UpstreamError(f"KOSIS API 오류 {code}: {msg}", provider="kosis")
    return data if isinstance(data, list) else []


def to_series_rows(query: Any, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """원본 행 → (표준 칸 dict 목록, 통계표 metadata)."""
    out: list[dict[str, Any]] = []
    units: dict[str, str] = {}
    for row in rows or []:
        d = from_period(row.get("PRD_DE"), row.get("PRD_SE") or query.prd_se)
        if d is None:
            continue
        unit = to_unit(row.get("UNIT_NM"))
        if row.get("ITM_ID") and unit:
            units[row["ITM_ID"]] = unit
        out.append({
            "date": d,
            "value": to_float(row.get("DT")),
            "item_id": row.get("ITM_ID"),
            "item_name": row.get("ITM_NM"),
            "category_id": row.get("C1"),
            "category_name": (row.get("C1_NM") or "").strip() or None,
            "category2_id": row.get("C2"),
            "category2_name": (row.get("C2_NM") or "").strip() or None,
            "unit": unit,
        })
    out.sort(key=lambda r: (r["date"], r["item_id"] or "", r["category_id"] or "", r["category2_id"] or ""))
    metadata = {
        "org_id": query.org_id,
        "tbl_id": query.tbl_id,
        "table_name": next((r["TBL_NM"] for r in rows or [] if r.get("TBL_NM")), None),
        "units": units,
        "updated_at": max((r.get("LST_CHN_DE") or "" for r in rows or []), default="") or None,
    }
    return out, metadata


@dataclass(frozen=True)
class TableQuery:
    """통계표 요청 한 번 — fetch_rows 가 읽는 칸."""

    org_id: str
    tbl_id: str
    prd_se: str
    itm_id: str = "ALL"
    obj_l1: str = "ALL"
    obj_l2: Optional[str] = None
    obj_l3: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


async def fetch_table(table: tuple[str, str], query: Any, credentials: Optional[dict[str, str]], **codes: Any) -> dict[str, Any]:
    """지표 fetcher 의 받아 오기 — {"rows": 표준 칸 dict 목록, "metadata": 통계표 정보}.

    table = (기관 ID, 통계표 ID), codes = itm_id · obj_l1 · obj_l2. 증감률용으로 요청 시작보다 1년 앞부터 받는다
    (잘라 내는 것은 helpers.indicator_rows).
    """
    org_id, tbl_id = table
    request = TableQuery(org_id=org_id, tbl_id=tbl_id, prd_se=query.prd_se,
                         start_date=lookback_start(query.start_date), end_date=query.end_date, **codes)
    rows, metadata = to_series_rows(request, await fetch_rows(request, credentials))
    return {"rows": rows, "metadata": metadata}


# ── symbol (표준 Series) ─────────────────────────────────
def parse_symbol(symbol: str) -> dict[str, str]:
    """'101/DT_1J22003/T/0' → {"org_id", "tbl_id", "itm_id", "obj_l1"[, "obj_l2"]}. 빠진 항목 · 분류1 은 ALL."""
    parts = [p.strip() for p in str(symbol).split("/")]
    if not 2 <= len(parts) <= 5 or not all(parts):
        raise ValueError(f"KOSIS symbol 은 '기관/통계표[/항목[/분류1[/분류2]]]' 꼴입니다: {symbol!r}")
    codes = dict(zip(("org_id", "tbl_id", "itm_id", "obj_l1", "obj_l2"), parts))
    codes.setdefault("itm_id", "ALL")
    codes.setdefault("obj_l1", "ALL")
    return codes


def split_symbols(v: Any) -> list[str]:
    """'101/A, 101/B/T' → ['101/A', '101/B/T'] (각각 parse_symbol 로 검사)."""
    symbols = [s.strip() for s in str(v or "").split(",") if s.strip()]
    if not symbols:
        raise ValueError("symbol 이 비었습니다")
    for s in symbols:
        parse_symbol(s)
    return symbols


def row_symbol(codes: dict[str, str], row: dict[str, Any]) -> str:
    """응답 행의 실제 코드로 채운 symbol — 기관/통계표/항목/분류1[/분류2]."""
    parts = [codes["org_id"], codes["tbl_id"], row.get("item_id"), row.get("category_id"), row.get("category2_id")]
    return "/".join(str(p) for p in parts if p)


def row_name(row: dict[str, Any]) -> Optional[str]:
    """항목명 · 분류 이름을 ' · ' 로 잇는다."""
    names = [row.get("item_name"), row.get("category_name"), row.get("category2_name")]
    return " · ".join(n for n in names if n) or None
