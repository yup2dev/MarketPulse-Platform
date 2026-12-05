"""게이트웨이(/api/data/{provider}/{model}) 의 파라미터 · 결과 다듬기.

위젯 계층은 모델과 상관없이 늘 같은 파라미터를 붙인다 (symbol · ticker · period=1y · 화면 변수). 플랫폼의 QueryParams 는
모르는 파라미터를 422 로 막으므로, 이 경로는 너그럽게 받는다:

    normalize_params   provider 는 경로가 정한다 · 빈 값은 뺀다 · 모델이 받지 않는 symbol · ticker 는 뺀다
                       period(1y · 6mo · ytd · max) → start_date · end_date (모델이 period 를 따로 받지 않을 때)
                       그래도 모델이 모르는 파라미터는 뺀다 → (보낼 값, 날짜 범위, 뺀 이름)
    filter_dated_rows  날짜가 있는 행 — 범위 밖을 거르고 최신이 위로 (모델이 날짜 범위를 받지 않아도 기간 선택이 동작한다)
"""
import re
from datetime import date, timedelta
from typing import Any, Optional

from MarketPulsePlatform.app.services.model_schema import DATE_KEYS

PERIOD_TOKEN = re.compile(r"^(\d+)(d|w|wk|mo|m|y)$")
UNIT_DAYS = {"d": 1, "w": 7, "wk": 7, "mo": 30, "m": 30, "y": 365}


def period_start(period: str, today: Optional[date] = None) -> Optional[date]:
    """기간 토큰 → 시작일. max 는 None (제한 없음), 기간 토큰이 아니면 ValueError."""
    p = str(period).strip().lower()
    today = today or date.today()
    if p in ("max", "all"):
        return None
    if p == "ytd":
        return today.replace(month=1, day=1)
    m = PERIOD_TOKEN.match(p)
    if not m:
        raise ValueError(p)
    return today - timedelta(days=UNIT_DAYS[m.group(2)] * int(m.group(1)))


def is_period_token(v: Any) -> bool:
    p = str(v).strip().lower()
    return p in ("max", "all", "ytd") or bool(PERIOD_TOKEN.match(p))


def accepted_names(fetcher: Any) -> set[str]:
    fields = fetcher.query_type().model_fields
    return set(fields) | {f.alias for f in fields.values() if f.alias}


def normalize_params(fetcher: Any, raw: dict[str, str]) -> tuple[dict[str, Any], tuple[Optional[str], Optional[str]], list[str]]:
    accepts = accepted_names(fetcher)
    params: dict[str, Any] = {k: v for k, v in raw.items() if v != "" and k != "provider"}
    if "ticker" in params and "ticker" not in accepts and "symbol" in accepts and "symbol" not in params:
        params["symbol"] = params["ticker"]
    start, end = params.get("start_date"), params.get("end_date")
    if "period" in params and "period" not in accepts and is_period_token(params["period"]):
        if not start:
            s = period_start(params["period"])
            start = s.isoformat() if s else None
        end = end or date.today().isoformat()
        params.pop("period")
        for k, v in (("start_date", start), ("end_date", end)):
            if v and k in accepts:
                params.setdefault(k, v)
    dropped = sorted(k for k in params if k not in accepts)
    return {k: v for k, v in params.items() if k in accepts}, (start, end), dropped


def row_date_key(rows: list) -> Optional[str]:
    if not rows or not isinstance(rows[0], dict):
        return None
    first = rows[0]
    return next((k for k in DATE_KEYS if k in first), None) or next((k for k in first if k.endswith("_date")), None)


def filter_dated_rows(rows: Any, start: Optional[str], end: Optional[str]) -> Any:
    """날짜 칸이 있는 행 목록 — 범위 밖 제거 · 최신이 위로. 날짜 칸이 없으면 그대로."""
    if not isinstance(rows, list):
        return rows
    key = row_date_key(rows)
    if key is None:
        return rows

    def day(r: dict) -> Optional[str]:
        v = r.get(key)
        return str(v)[:10] if v not in (None, "") else None

    lo, hi = (str(start)[:10] if start else None), (str(end)[:10] if end else None)
    if lo or hi:
        rows = [r for r in rows if (d := day(r)) is not None and (lo is None or d >= lo) and (hi is None or d <= hi)]
    # 같은 날 안(분봉)도 시각 순서가 맞게 날짜 칸 전체로 정렬한다
    return sorted(rows, key=lambda r: str(r.get(key) or ""), reverse=True)
