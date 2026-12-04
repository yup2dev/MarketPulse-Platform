"""KIS 도우미 — REST 공통(access_token 관리 + GET, KIS 로 요청을 보내는 곳은 여기 하나) · 순위 응답 정규화.

공식 문서: https://apiportal.koreainvestment.com (OAuth 인증 /oauth2/tokenP · 국내주식 시세 · 순위분석)
REST 조회는 OAuth access_token 이 필요하다 — 24시간 유효해서 (appkey, env)별로 프로세스 메모리에 보관한다.
토큰 발급은 분당 1회로 제한되므로 같은 키의 동시 발급은 잠금으로 한 번만 한다.
"""
import asyncio
import time
import weakref
from typing import Any, Literal

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import UpstreamError

Env = Literal["real", "paper"]

REST_URL: dict[str, str] = {
    "real": "https://openapi.koreainvestment.com:9443",
    "paper": "https://openapivts.koreainvestment.com:29443",
}

#: 만료 몇 초 전에 새로 받는가
REFRESH_MARGIN = 60

# (appkey, env) → (token, 만료 시각 epoch)
_tokens: dict[tuple[str, str], tuple[str, float]] = {}
_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()


def _lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _locks.get(loop)
    if lock is None:
        lock = _locks[loop] = asyncio.Lock()
    return lock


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
            raise UpstreamError("KIS access_token 발급 실패", provider="kis", response_keys=sorted(data or {}))
        _tokens[key] = (token, time.time() + int(data.get("expires_in", 86400)))
        return token


async def kis_get(path: str, tr_id: str, params: dict[str, Any], appkey: str, appsecret: str, env: str = "real", tr_cont: str = "") -> Any:
    """KIS REST GET → JSON. 인증 헤더는 여기서 만든다."""
    headers = {
        "content-type": "application/json; charset=utf-8",
        "authorization": f"Bearer {await access_token(appkey, appsecret, env)}",
        "appkey": appkey,
        "appsecret": appsecret,
        "tr_id": tr_id,
        "custtype": "P",
        "tr_cont": tr_cont,
    }
    return await http.amake_json_request(f"{REST_URL[env]}{path}", params=params, headers=headers, timeout=10)


# ── 순위 ────────────────────────────────────────────────
FLUCTUATION = ("/uapi/domestic-stock/v1/ranking/fluctuation", "FHPST01700000")
VOLUME = ("/uapi/domestic-stock/v1/quotations/volume-rank", "FHPST01710000")

#: market → FID_INPUT_ISCD (0000 전체 · 0001 코스피 · 1001 코스닥)
MARKET_ISCD = {"all": "0000", "domestic": "0000", "kospi": "0001", "kosdaq": "1001"}
#: 전일대비부호 4 · 5 = 하락
NEGATIVE_SIGNS = {"4", "5"}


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


def normalize(o: dict[str, Any]) -> dict[str, Any]:
    """KIS output 항목 → 표준 순위 행. 엔드포인트별 필드명 차이를 흡수한다."""
    code = o.get("mksc_shrn_iscd") or o.get("stck_shrn_iscd") or ""
    price = to_float(o.get("stck_prpr"))
    pct = to_float(o.get("prdy_ctrt"))
    if o.get("prdy_vrss_sign") in NEGATIVE_SIGNS and pct > 0:
        pct = -pct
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
