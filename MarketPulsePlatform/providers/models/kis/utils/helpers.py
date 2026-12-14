"""KIS 도우미 — REST 공통(access_token 관리 + GET/POST, KIS 로 요청을 보내는 곳은 여기 하나) · 응답 정규화.

공식 문서: https://apiportal.koreainvestment.com (OAuth 인증 /oauth2/tokenP · 국내주식 시세 · 순위분석 · 주문/계좌)
REST 조회는 OAuth access_token 이 필요하다 — 24시간 유효해서 (appkey, env)별로 프로세스 메모리에 보관한다.
토큰 발급은 분당 1회로 제한되므로 같은 키의 동시 발급은 잠금으로 한 번만 한다.

응답 꼴: {"rt_cd": "0" 성공 · 그 밖은 실패, "msg_cd", "msg1", "output" | "output1" · "output2"}
  토큰 오류(EGW00121 · EGW00123 …) → UnauthorizedError, 호출 제한(EGW00201) → RateLimitError, 그 밖 → UpstreamError

어디서 도는가
  시세 · 차트 · 순위        서버 (운영자 키)
  계좌 잔고 · 주문 미리보기  사용자 PC 의 exe (그 PC 에 저장한 키 — 서버로 보내지 않는다)
  주문 보내기              place_order — ORDERS_ENABLED 가 False 라 네트워크에 닿기 전에 막힌다
"""
import asyncio
import time
import weakref
from datetime import date, datetime, timedelta
from typing import Any, Literal, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import (
    EmptyDataError, InvalidParamsError, MpError, RateLimitError, UnauthorizedError, UpstreamError,
)

Env = Literal["real", "paper"]

REST_URL: dict[str, str] = {
    "real": "https://openapi.koreainvestment.com:9443",
    "paper": "https://openapivts.koreainvestment.com:29443",
}

#: 만료 몇 초 전에 새로 받는가
REFRESH_MARGIN = 60
#: 동시에 보내는 요청 수 — KIS 호출 제한(실전 초당 20건 · 모의 초당 2건) 안쪽
PARALLEL = {"real": 5, "paper": 1}

# (appkey, env) → (token, 만료 시각 epoch)
_tokens: dict[tuple[str, str], tuple[str, float]] = {}
_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()
_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Semaphore]]" = weakref.WeakKeyDictionary()


def _lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _locks.get(loop)
    if lock is None:
        lock = _locks[loop] = asyncio.Lock()
    return lock


def _slot(env: str) -> asyncio.Semaphore:
    by_env = _slots.setdefault(asyncio.get_running_loop(), {})
    if env not in by_env:
        by_env[env] = asyncio.Semaphore(PARALLEL.get(env, 1))
    return by_env[env]


def kis_env(credentials: Optional[dict[str, str]]) -> str:
    """kis_env 키 → real · paper (그 밖의 값은 real)."""
    env = ((credentials or {}).get("kis_env") or "real").strip().lower()
    return env if env in REST_URL else "real"


async def access_token(appkey: str, appsecret: str, env: str = "real") -> str:
    """OAuth access_token (보관된 것이 만료 REFRESH_MARGIN 초 전이면 새로 받는다)."""
    key = (appkey, env)
    async with _lock():
        cached = _tokens.get(key)
        if cached and cached[1] > time.time() + REFRESH_MARGIN:
            return cached[0]
        data = await http.amake_json_request(
            f"{REST_URL[env]}/oauth2/tokenP",
            method="POST",
            json_body={"grant_type": "client_credentials", "appkey": appkey, "appsecret": appsecret},
            timeout=10,
        )
        token = (data or {}).get("access_token")
        if not token:
            raise UnauthorizedError(f"KIS access_token 발급 실패: {(data or {}).get('error_description') or '응답에 토큰이 없습니다'}",
                                    provider="kis")
        _tokens[key] = (token, time.time() + int(data.get("expires_in", 86400)))
        return token


def _headers(token: str, appkey: str, appsecret: str, tr_id: str, tr_cont: str) -> dict[str, str]:
    return {
        "content-type": "application/json; charset=utf-8",
        "authorization": f"Bearer {token}",
        "appkey": appkey,
        "appsecret": appsecret,
        "tr_id": tr_id,
        "custtype": "P",
        "tr_cont": tr_cont,
    }


async def kis_get(path: str, tr_id: str, params: dict[str, Any], appkey: str, appsecret: str, env: str = "real", tr_cont: str = "") -> Any:
    """KIS REST GET → JSON (rt_cd 검사까지). 인증 헤더는 여기서 만든다."""
    token = await access_token(appkey, appsecret, env)
    async with _slot(env):
        data = await http.amake_json_request(f"{REST_URL[env]}{path}", params=params,
                                             headers=_headers(token, appkey, appsecret, tr_id, tr_cont), timeout=10)
    return check_response(data)


def check_response(data: Any) -> Any:
    """rt_cd 가 "0" 이 아니면 예외. rt_cd 가 없는 응답(옛 엔드포인트)은 그대로 통과."""
    if not isinstance(data, dict) or str(data.get("rt_cd", "0")) == "0":
        return data
    code, msg = str(data.get("msg_cd") or ""), str(data.get("msg1") or "").strip()
    if code in TOKEN_ERRORS:
        raise UnauthorizedError(f"KIS 인증 오류: {msg} ({code})", provider="kis")
    if code in RATE_LIMIT_ERRORS:
        raise RateLimitError(f"KIS 호출 제한: {msg} ({code})", provider="kis")
    raise UpstreamError(f"KIS 오류: {msg or '알 수 없는 오류'} ({code or data.get('rt_cd')})", provider="kis", msg_cd=code)


#: 토큰 · 키 오류 — 만료 · 형식 오류 · 앱키 불일치
TOKEN_ERRORS = frozenset({"EGW00121", "EGW00122", "EGW00123", "EGW00102", "EGW00103", "EGW00105"})
#: 초당 호출 수 초과
RATE_LIMIT_ERRORS = frozenset({"EGW00201"})


# ── 값 ──────────────────────────────────────────────────
def to_float(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def to_int(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def num(v: Any) -> Optional[float]:
    """빈 문자열 · 없음은 None (0 과 구분)."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def signed_rate(rate: Any, sign: Any) -> float:
    """전일대비율 — 부호 칸(4 · 5 = 하락)이 따로 오는 엔드포인트가 있어 합친다."""
    pct = to_float(rate)
    return -pct if str(sign) in NEGATIVE_SIGNS and pct > 0 else pct


def ymd(d: date) -> str:
    return d.strftime("%Y%m%d")


def parse_ymd(v: Any) -> Optional[date]:
    try:
        return datetime.strptime(str(v), "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def split_codes(v: Any) -> list[str]:
    """'005930, 000660.KS' → ['005930', '000660'] — 국내 6자리 단축코드 (ETF · ETN 의 영문 포함 코드도)."""
    raw = v if isinstance(v, (list, tuple)) else str(v or "").split(",")
    out: list[str] = []
    for s in raw:
        code = str(s).strip().upper().split(".")[0]
        if code.startswith("A") and len(code) == 7:   # 'A005930' (HTS 표기)
            code = code[1:]
        if not code:
            continue
        if len(code) != 6 or not code.isalnum():
            raise InvalidParamsError(f"국내 종목 코드는 6자리입니다: {s!r}", provider="kis")
        if code not in out:
            out.append(code)
    if not out:
        raise InvalidParamsError("종목 코드가 필요합니다", provider="kis")
    return out


def split_account(account: str) -> tuple[str, str]:
    """계좌번호 '12345678-01' · '1234567801' → (CANO 8자리, ACNT_PRDT_CD 2자리)."""
    digits = "".join(ch for ch in str(account or "") if ch.isdigit())
    if len(digits) != 10:
        raise InvalidParamsError("KIS 계좌번호는 8자리-2자리(예: 12345678-01)입니다", provider="kis")
    return digits[:8], digits[8:]


def mask_account(account: str) -> str:
    """'12345678-01' → '1234****-01' (로그 · 미리보기에 그대로 내지 않는다)."""
    cano, prdt = split_account(account)
    return f"{cano[:4]}****-{prdt}"


# ── 순위 ────────────────────────────────────────────────
FLUCTUATION = ("/uapi/domestic-stock/v1/ranking/fluctuation", "FHPST01700000")
VOLUME = ("/uapi/domestic-stock/v1/quotations/volume-rank", "FHPST01710000")

#: market → FID_INPUT_ISCD (0000 전체 · 0001 코스피 · 1001 코스닥)
MARKET_ISCD = {"all": "0000", "domestic": "0000", "kospi": "0001", "kosdaq": "1001"}
#: 전일대비부호 4 · 5 = 하락
NEGATIVE_SIGNS = {"4", "5"}


def normalize(o: dict[str, Any]) -> dict[str, Any]:
    """KIS output 항목 → 표준 순위 행. 엔드포인트별 필드명 차이를 흡수한다."""
    code = o.get("mksc_shrn_iscd") or o.get("stck_shrn_iscd") or ""
    price = to_float(o.get("stck_prpr"))
    pct = signed_rate(o.get("prdy_ctrt"), o.get("prdy_vrss_sign"))
    volume = to_int(o.get("acml_vol"))
    return {
        "stk_cd": code,
        "stk_nm": o.get("hts_kor_isnm") or code,
        "curr": "KRW",
        "close_price": price,
        "change_rate": round(pct, 4),
        "volume": volume,
        "trade_value": to_float(o.get("acml_tr_pbmn")) or price * volume,   # 응답에 없으면 가격 × 거래량 근사
    }


def ranking_params(sort_by: str, iscd: str) -> tuple[tuple[str, str], dict[str, str]]:
    """정렬 → (엔드포인트, 요청 파라미터)."""
    if sort_by in ("gainers", "losers"):
        return FLUCTUATION, {
            "fid_cond_mrkt_div_code": "J", "fid_cond_scr_div_code": "20170", "fid_input_iscd": iscd,
            "fid_rank_sort_cls_code": "0" if sort_by == "gainers" else "1",   # 0 상승률 · 1 하락률
            "fid_input_cnt_1": "0", "fid_prc_cls_code": "0", "fid_input_price_1": "", "fid_input_price_2": "",
            "fid_vol_cnt": "", "fid_trgt_cls_code": "0", "fid_trgt_exls_cls_code": "0", "fid_div_cls_code": "0",
            "fid_rsfl_rate1": "", "fid_rsfl_rate2": "",
        }
    return VOLUME, {
        "fid_cond_mrkt_div_code": "J", "fid_cond_scr_div_code": "20171", "fid_input_iscd": iscd, "fid_div_cls_code": "0",
        "fid_blng_cls_code": "3" if sort_by == "trade_value" else "0",   # 0 거래량순 · 3 거래금액순
        "fid_trgt_cls_code": "0000000000", "fid_trgt_exls_cls_code": "0000000000",
        "fid_input_price_1": "", "fid_input_price_2": "", "fid_vol_cnt": "",
    }


# ── 현재가 ──────────────────────────────────────────────
PRICE = ("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100")


def quote_row(code: str, o: dict[str, Any]) -> dict[str, Any]:
    """inquire-price output → EquityQuote 행. 시가총액(hts_avls)은 억원 → 원."""
    cap = num(o.get("hts_avls"))
    return {
        "symbol": code,
        "name": o.get("hts_kor_isnm") or None,
        "last_price": num(o.get("stck_prpr")),
        "change": -abs(to_float(o.get("prdy_vrss"))) if str(o.get("prdy_vrss_sign")) in NEGATIVE_SIGNS else to_float(o.get("prdy_vrss")),
        "change_percent": signed_rate(o.get("prdy_ctrt"), o.get("prdy_vrss_sign")),
        "volume": to_int(o.get("acml_vol")),
        "trade_value": num(o.get("acml_tr_pbmn")),
        "previous_close": num(o.get("stck_sdpr")),
        "open": num(o.get("stck_oprc")),
        "day_high": num(o.get("stck_hgpr")),
        "day_low": num(o.get("stck_lwpr")),
        "year_high": num(o.get("w52_hgpr")),
        "year_low": num(o.get("w52_lwpr")),
        "market_cap": cap * 1e8 if cap is not None else None,
        "pe_ratio": num(o.get("per")),
        "pb_ratio": num(o.get("pbr")),
        "eps": num(o.get("eps")),
        "bps": num(o.get("bps")),
        "foreign_ratio": num(o.get("hts_frgn_ehrt")),
        "sector": o.get("bstp_kor_isnm") or None,
    }


# ── 기간별 시세 (일 · 주 · 월봉) ───────────────────────────
DAILY_CHART = ("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100")
INDEX_CHART = ("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100")
#: interval → FID_PERIOD_DIV_CODE
PERIOD_CODE = {"1d": "D", "1wk": "W", "1mo": "M"}
#: 벤치마크 → 업종 지수 코드
INDEX_CODE = {"kospi": "0001", "kosdaq": "1001", "kospi200": "2001"}
INDEX_NAME = {"kospi": "KOSPI", "kosdaq": "KOSDAQ", "kospi200": "KOSPI 200"}
#: 한 번에 오는 최대 봉 수 · 한 종목에 보내는 최대 요청 수 (100봉 × 30 ≈ 일봉 12년)
CHART_PAGE = 100
MAX_CHART_CALLS = 30


def bar_row(o: dict[str, Any]) -> Optional[dict[str, Any]]:
    """종목 차트 output2 항목 → EquityHistorical 행 (날짜 없는 빈 칸은 None)."""
    d = parse_ymd(o.get("stck_bsop_date"))
    if d is None:
        return None
    return {"date": d, "open": num(o.get("stck_oprc")), "high": num(o.get("stck_hgpr")), "low": num(o.get("stck_lwpr")),
            "close": num(o.get("stck_clpr")), "volume": to_int(o.get("acml_vol")), "trade_value": num(o.get("acml_tr_pbmn"))}


def index_bar_row(o: dict[str, Any]) -> Optional[dict[str, Any]]:
    """업종 지수 차트 output2 항목 → 봉 행."""
    d = parse_ymd(o.get("stck_bsop_date"))
    if d is None:
        return None
    return {"date": d, "open": num(o.get("bstp_nmix_oprc")), "high": num(o.get("bstp_nmix_hgpr")),
            "low": num(o.get("bstp_nmix_lwpr")), "close": num(o.get("bstp_nmix_prpr")), "volume": to_int(o.get("acml_vol"))}


async def chart(code: str, start: date, end: date, interval: str, appkey: str, appsecret: str, env: str,
                index: bool = False, adjusted: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """기간 봉 전부 (오래된 것부터) + output1(종목 정보). 한 번에 100봉이라 끝 날짜를 당겨 가며 이어 받는다."""
    (path, tr_id), to_row = (INDEX_CHART, index_bar_row) if index else (DAILY_CHART, bar_row)
    by_date: dict[date, dict[str, Any]] = {}
    info: dict[str, Any] = {}
    cursor = end
    for _ in range(MAX_CHART_CALLS):
        params = {"fid_cond_mrkt_div_code": "U" if index else "J", "fid_input_iscd": code,
                  "fid_input_date_1": ymd(start), "fid_input_date_2": ymd(cursor),
                  "fid_period_div_code": PERIOD_CODE.get(interval, "D")}
        if not index:
            params["fid_org_adj_prc"] = "0" if adjusted else "1"   # 0 수정주가 · 1 원주가
        data = await kis_get(path, tr_id, params, appkey, appsecret, env) or {}
        info = info or (data.get("output1") or {})
        rows = [r for r in (to_row(o) for o in data.get("output2") or []) if r and start <= r["date"] <= cursor]
        if not rows:
            break
        for r in rows:
            by_date.setdefault(r["date"], r)
        oldest = min(r["date"] for r in rows)
        if len(rows) < CHART_PAGE or oldest <= start:
            break
        cursor = oldest - timedelta(days=1)
    return [by_date[d] for d in sorted(by_date)], info


# ── 계좌 (사용자 PC 의 exe 에서만) ─────────────────────────
#: 주식잔고조회 — tr_id 는 실전 · 모의가 다르다
BALANCE_PATH = "/uapi/domestic-stock/v1/trading/inquire-balance"
BALANCE_TR = {"real": "TTTC8434R", "paper": "VTTC8434R"}
#: 잔고 연속 조회 최대 횟수 (한 번에 실전 50 · 모의 20 종목)
MAX_BALANCE_PAGES = 10


def balance_params(cano: str, prdt: str, fk: str = "", nk: str = "") -> dict[str, str]:
    return {"CANO": cano, "ACNT_PRDT_CD": prdt, "AFHR_FLPR_YN": "N", "OFL_YN": "", "INQR_DVSN": "02", "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N", "PRCS_DVSN": "00",
            "CTX_AREA_FK100": fk, "CTX_AREA_NK100": nk}


def holding_row(o: dict[str, Any]) -> Optional[dict[str, Any]]:
    """잔고 output1 항목 → 보유 종목 행 (수량 0 은 None — 당일 전량 매도한 종목)."""
    qty = to_int(o.get("hldg_qty"))
    if qty <= 0:
        return None
    return {
        "symbol": o.get("pdno") or "",
        "name": o.get("prdt_name") or None,
        "quantity": qty,
        "orderable_quantity": to_int(o.get("ord_psbl_qty")),
        "avg_price": num(o.get("pchs_avg_pric")),
        "last_price": num(o.get("prpr")),
        "change_percent": num(o.get("fltt_rt")),
        "purchase_amount": num(o.get("pchs_amt")),
        "market_value": num(o.get("evlu_amt")),
        "profit_loss": num(o.get("evlu_pfls_amt")),
        "profit_loss_rate": num(o.get("evlu_pfls_rt")),
    }


def balance_summary(o: dict[str, Any], holdings: list[dict[str, Any]]) -> dict[str, Any]:
    """잔고 output2[0] → 계좌 요약 (metadata)."""
    invested = sum(h.get("purchase_amount") or 0 for h in holdings)
    value = sum(h.get("market_value") or 0 for h in holdings)
    return {
        "cash": num(o.get("dnca_tot_amt")),                      # 예수금
        "cash_d2": num(o.get("prvs_rcdl_excc_amt")),            # D+2 예수금 (결제 후)
        "stock_value": num(o.get("scts_evlu_amt")) if o.get("scts_evlu_amt") not in (None, "") else value,
        "total_value": num(o.get("tot_evlu_amt")),              # 총평가금액 (예수금 포함)
        "net_asset": num(o.get("nass_amt")),
        "purchase_amount": num(o.get("pchs_amt_smtl_amt")) if o.get("pchs_amt_smtl_amt") not in (None, "") else invested,
        "profit_loss": num(o.get("evlu_pfls_smtl_amt")),
        "holdings": len(holdings),
        "currency": "KRW",
    }


def add_weights(holdings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """평가금액 비중(%) — 주식 평가액 합계 기준."""
    total = sum(h.get("market_value") or 0 for h in holdings)
    for h in holdings:
        h["weight"] = round((h.get("market_value") or 0) / total * 100, 4) if total else None
    return holdings


async def balance(account: str, appkey: str, appsecret: str, env: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """보유 종목 전부(연속 조회) + 계좌 요약."""
    cano, prdt = split_account(account)
    by_code: dict[str, dict[str, Any]] = {}
    summary_src: dict[str, Any] = {}
    fk = nk = ""
    for page in range(MAX_BALANCE_PAGES):
        data = await kis_get(BALANCE_PATH, BALANCE_TR[env], balance_params(cano, prdt, fk, nk), appkey, appsecret, env,
                             tr_cont="N" if page else "") or {}
        items = data.get("output1") or []
        for r in (holding_row(o) for o in items):
            if r and r["symbol"]:
                by_code.setdefault(r["symbol"], r)
        out2 = data.get("output2") or []
        summary_src = (out2[0] if isinstance(out2, list) and out2 else out2 if isinstance(out2, dict) else {}) or summary_src
        next_fk, next_nk = str(data.get("ctx_area_fk100") or "").strip(), str(data.get("ctx_area_nk100") or "").strip()
        if not items or not next_nk or (next_fk, next_nk) == (fk.strip(), nk.strip()):
            break
        fk, nk = data.get("ctx_area_fk100") or "", data.get("ctx_area_nk100") or ""
    holdings = add_weights(sorted(by_code.values(), key=lambda h: -(h.get("market_value") or 0)))
    return holdings, balance_summary(summary_src, holdings)


# ── 주문 (미리보기만 — 보내기는 막혀 있다) ────────────────
#: 주문을 실제로 보내는가. 의도적으로 False — 켜려면 코드를 바꿔 새 exe 를 배포해야 한다 (환경 변수 · 설정으로 켜지 않는다).
ORDERS_ENABLED = False

ORDER_PATH = "/uapi/domestic-stock/v1/trading/order-cash"
#: (env, side) → tr_id
ORDER_TR = {("real", "buy"): "TTTC0012U", ("real", "sell"): "TTTC0011U",
            ("paper", "buy"): "VTTC0012U", ("paper", "sell"): "VTTC0011U"}
#: order_type → ORD_DVSN (00 지정가 · 01 시장가)
ORDER_DIVISION = {"limit": "00", "market": "01"}


class OrdersDisabledError(MpError):
    """주문 보내기가 꺼져 있다 (ORDERS_ENABLED = False)."""

    status_code = 403
    code = "orders_disabled"


def build_order(account: str, symbol: str, side: str, quantity: int, order_type: str = "limit",
                price: Optional[float] = None, env: str = "real") -> dict[str, Any]:
    """주문 요청(경로 · tr_id · 본문)을 만든다 — 검증만 하고 보내지 않는다."""
    code = split_codes(symbol)[0]
    cano, prdt = split_account(account)
    if side not in ("buy", "sell"):
        raise InvalidParamsError("side 는 buy 또는 sell 입니다", provider="kis")
    if order_type not in ORDER_DIVISION:
        raise InvalidParamsError("order_type 은 limit 또는 market 입니다", provider="kis")
    if not isinstance(quantity, int) or quantity <= 0:
        raise InvalidParamsError("수량은 1 이상의 정수입니다", provider="kis")
    if order_type == "limit" and (price is None or price <= 0):
        raise InvalidParamsError("지정가 주문은 가격이 필요합니다", provider="kis")
    unit_price = 0 if order_type == "market" else int(price)   # 원 단위 (호가 단위 검사는 KIS 가 한다)
    return {
        "path": ORDER_PATH,
        "tr_id": ORDER_TR[(env, side)],
        "body": {"CANO": cano, "ACNT_PRDT_CD": prdt, "PDNO": code, "ORD_DVSN": ORDER_DIVISION[order_type],
                 "ORD_QTY": str(quantity), "ORD_UNPR": str(unit_price)},
    }


async def place_order(order: dict[str, Any], appkey: str, appsecret: str, env: str = "real") -> dict[str, Any]:
    """build_order 의 요청을 보낸다. ORDERS_ENABLED 가 False 면 토큰도 받지 않고 바로 막는다."""
    if not ORDERS_ENABLED:
        raise OrdersDisabledError("주문 보내기는 꺼져 있습니다 — 미리보기(OrderPreview)만 할 수 있습니다.", provider="kis")
    token = await access_token(appkey, appsecret, env)
    async with _slot(env):
        data = await http.amake_json_request(f"{REST_URL[env]}{order['path']}", method="POST", json_body=order["body"],
                                             headers=_headers(token, appkey, appsecret, order["tr_id"], ""), timeout=10)
    out = check_response(data).get("output") or {}
    return {"order_no": out.get("ODNO"), "order_time": out.get("ORD_TMD"), "message": data.get("msg1")}


def require_rows(rows: list[Any], what: str) -> list[Any]:
    if not rows:
        raise EmptyDataError(f"{what} 데이터가 없습니다.", provider="kis")
    return rows
