"""db 도우미 — fetcher 들이 같이 쓰는 값 변환 · 조회 · 행 만들기. 테이블 정의는 utils/schema.py."""
from collections import defaultdict
from datetime import date
from typing import Any, Optional
from urllib.parse import parse_qsl

from MarketPulsePlatform.core.common import EmptyDataError

from MarketPulsePlatform.providers.models.db.utils.schema import (
    INDUSTRY_DATASET_SERIES, INDUSTRY_DATASETS, MBS_IN_FX_STBD, MBS_IN_INSTI_PORT_HIST, MBS_IN_STK_PROFILE, MBS_IN_STK_STBD,
)

#: 스크리너 범위 조건을 걸 수 있는 지표 — 각각 <지표>_min · <지표>_max 파라미터가 생긴다
RANGE_FIELDS = (
    "market_cap", "beta", "pe_ratio", "pb_ratio", "roe", "roa", "profit_margin",
    "debt_to_equity", "current_ratio", "quick_ratio",
    "price", "change_1d", "return_1w", "return_1m", "return_3m", "return_6m", "return_1y", "trade_value",
)
#: 기간별 수익률 표(mbs_in_stk_period_rtn)의 기간 → 스크리너 칸 (%)
PERIOD_RETURN_FIELDS = {"1d": "change_1d", "1w": "return_1w", "1mo": "return_1m", "3mo": "return_3m", "6mo": "return_6m", "1y": "return_1y"}
#: 정렬할 수 있는 칸
SCREENER_SORTS = ["trade_value", "market_cap", "change_1d", "return_1w", "return_1m", "return_3m", "return_6m", "return_1y",
                  "price", "pe_ratio", "pb_ratio", "roe", "name"]


# ── 값 ──────────────────────────────────────────────────
def to_float(v: Any) -> Optional[float]:
    """DECIMAL · 숫자 → float (None 은 None)."""
    return None if v is None else float(v)


def codes(text: Optional[str], upper: bool = False) -> list[str]:
    """'AAPL, msft' → ['AAPL', 'msft'] (upper=True 면 대문자로)."""
    out = [c.strip() for c in (text or "").split(",") if c.strip()]
    return [c.upper() for c in out] if upper else out


def nonzero_float(v: Any) -> Optional[float]:
    """0 · None → None (0 은 '없음' 으로 본다 — 적재 관례)."""
    return float(v) if v else None


def ratio_to_pct(v: Any) -> Optional[float]:
    """0.12 → 12.0."""
    return float(v) * 100 if v is not None else None


# ── 조회 · 행 ────────────────────────────────────────────
def latest_fx(db: Any, fx_cd: str, on_or_before: Any) -> Optional[MBS_IN_FX_STBD]:
    """그 날(또는 그 전) 가장 최근 환율 행."""
    q = db.query(MBS_IN_FX_STBD).filter(MBS_IN_FX_STBD.fx_cd == fx_cd)
    if on_or_before is not None:
        q = q.filter(MBS_IN_FX_STBD.base_ymd <= on_or_before)
    return q.order_by(MBS_IN_FX_STBD.base_ymd.desc()).first()


#: 한 날짜에 필요한 종목이 이보다 많으면 그 날 행을 통째로 읽는다 (기준일 색인). 적으면 (종목, 날짜) 고유 색인으로 그 종목만
WHOLE_DAY = 500


def daily_volumes(db: Any, by_day: dict[Any, list[str]]) -> dict[tuple[str, Any], int]:
    """(종목, 기준일) → 그 날 일봉 거래량. 종목마다 기준일이 다르다 (미국 · 한국 장 마감, 늦게 받은 종목).

    기준일이 여러 날이라 base_ymd IN (...) 으로 읽으면 날마다 전 종목(×1.4만)을 읽는다 — 날마다 필요한 만큼만 읽는다.
    """
    d = MBS_IN_STK_STBD
    out: dict[tuple[str, Any], int] = {}
    for day, codes in by_day.items():
        need = set(codes)
        if len(codes) > WHOLE_DAY:
            q = db.query(d.stk_cd, d.volume).filter(d.base_ymd == day, d.volume.isnot(None))
            out.update({(cd, day): vol for cd, vol in q if cd in need})
            continue
        for i in range(0, len(codes), WHOLE_DAY):
            q = db.query(d.stk_cd, d.volume).filter(d.base_ymd == day, d.stk_cd.in_(codes[i:i + WHOLE_DAY]), d.volume.isnot(None))
            out.update({(cd, day): vol for cd, vol in q})
    return out


def holding_periods(db: Any, key: Optional[str] = None) -> dict[str, list[str]]:
    """기관별 적재 분기 (최신순)."""
    h = MBS_IN_INSTI_PORT_HIST
    q = db.query(h.institution_key, h.period)
    if key is not None:
        q = q.filter(h.institution_key == key)
    out: dict[str, list[str]] = defaultdict(list)
    for k, period in q.order_by(h.period.desc()):
        out[k].append(period)
    return out


def profile_row(r: MBS_IN_STK_PROFILE) -> dict[str, Any]:
    """프로필 테이블 행 → EquityInfo 행."""
    return {
        "symbol": r.stk_cd, "name": r.stk_nm, "sector": r.sector, "industry": r.industry,
        "description": r.description, "website": r.website, "ceo": r.ceo, "employees": r.employees,
        "country": r.country, "exchange": r.exchange, "currency": r.currency, "ipo_date": r.ipo_date,
        "image": r.image_url, "market_cap": to_float(r.market_cap), "price": to_float(r.price), "beta": to_float(r.beta),
        "in_sp500": r.in_sp500, "in_nasdaq100": r.in_nasdaq100, "in_dow30": r.in_dow30,
    }


def stock_list_row(item: dict[str, Any]) -> dict[str, Any]:
    """마스터 · 시세 테이블 행 → StockList 행 (빈 칸 기본값)."""
    return {
        "ticker_cd": item["ticker_cd"],
        "ticker_nm": item.get("ticker_nm") or item["ticker_cd"],
        "asset_type": item.get("asset_type") or "stock",
        "curr": item.get("curr") or "USD",
        "sector": item.get("sector") or "",
        "industry": item.get("industry") or "",
        "exchange": item.get("exchange") or "",
        "country": item.get("country"),
        "is_active": item.get("is_active") is not False,   # 비어 있으면 활성
    }


def period_returns(rows: list[Any]) -> dict[str, dict[str, Any]]:
    """기간별 수익률 행 → 종목 → {price, change_1d … return_1y, trade_value, volume, price_date}. 가격 · 거래대금은 1d 행."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        field = PERIOD_RETURN_FIELDS.get(r.period)
        if field is None:
            continue
        d = out.setdefault(r.stk_cd, {})
        d[field] = to_float(r.change_rate)
        if r.period == "1d" or "price" not in d:
            d["price"] = to_float(r.close_price)
            d["price_date"] = r.base_ymd
        if r.period == "1d":
            d["trade_value"] = to_float(r.trade_value)
            d["volume"] = r.volume
    return out


def screener_sorted(rows: list[dict[str, Any]], sort_by: str, ascending: bool) -> list[dict[str, Any]]:
    """정렬 — 값이 없는 행은 늘 뒤로."""
    if sort_by == "name":
        return sorted(rows, key=lambda r: str(r.get("name") or r["symbol"]), reverse=not ascending)
    have = [r for r in rows if r.get(sort_by) is not None]
    rest = [r for r in rows if r.get(sort_by) is None]
    return sorted(have, key=lambda r: r[sort_by], reverse=not ascending) + rest


def screener_matches(row: dict[str, Any], q: Any) -> bool:
    """스크리너 행이 조건(시장 · 섹터 · 산업 · 거래소 · 범위)에 맞는가."""
    if q.market == "domestic" and row.get("currency") != "KRW":
        return False
    if q.market == "overseas" and row.get("currency") == "KRW":
        return False
    if q.sector:
        wanted = {s.strip().lower() for s in q.sector.split(",") if s.strip()}
        if (row.get("sector") or "").lower() not in wanted:
            return False
    if q.industry and (row.get("industry") or "").lower() != q.industry.lower():
        return False
    if q.exchange and (row.get("exchange") or "").upper() != q.exchange.upper():
        return False
    for f in RANGE_FIELDS:
        lo, hi, v = getattr(q, f"{f}_min"), getattr(q, f"{f}_max"), row.get(f)
        if (lo is not None or hi is not None) and v is None:
            return False
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            return False
    return True


# ── 산업 화면 ───────────────────────────────────────────

#: 기간 → 마지막 시점에서 몇 개월 (None = 전부)
INDUSTRY_PERIODS: dict[str, Optional[int]] = {"1y": 12, "3y": 36, "5y": 60, "10y": 120, "max": None}
#: 차트 · 카드 · 표가 같은 요청(같은 캐시)을 쓰게 늘 이만큼 받아 잘라 쓴다
INDUSTRY_FETCH_YEARS = 10


def query_string(text: Optional[str]) -> dict[str, str]:
    """'flow=export&category=dram' → {'flow': 'export', 'category': 'dram'}."""
    return dict(parse_qsl(text or "", keep_blank_values=True))


def months_since(rows: list[dict[str, Any]], months: Optional[int]) -> list[dict[str, Any]]:
    """날짜 오름차순 행 — 마지막 시점에서 months 개월 (그 달 포함)."""
    if not months or not rows:
        return rows
    last = str(rows[-1]["date"])
    y, m = divmod(int(last[:4]) * 12 + int(last[5:7]) - 1 - (months - 1), 12)
    first = f"{y:04d}-{m + 1:02d}-01"
    return [r for r in rows if str(r["date"]) >= first]


def industry_value(v: Optional[float], unit: Optional[str]) -> str:
    if v is None:
        return "—"
    if unit == "USD":
        for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if abs(v) >= div:
                return f"${v / div:,.2f}{suffix}"
        return f"${v:,.0f}"
    return f"{v:,.1f}"


def signed_pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:+.1f}%"


def industry_cards(rows: list[dict[str, Any]], unit: Optional[str]) -> list[dict[str, Any]]:
    """데이터셋 요약 카드 — 최신 · 전년 대비 · 직전 대비 · 최근 3기간 평균 YoY · 올해 누적(금액) 또는 1년 평균(지수) · 1년 최고·최저.

    rows = 날짜 오름차순 {date, value, yoy, mom}.
    """
    if not rows:
        return []
    last = rows[-1]
    day = str(last["date"])
    recent = [r["yoy"] for r in rows[-3:] if r.get("yoy") is not None]
    avg3 = sum(recent) / len(recent) if recent else None
    valued = [r for r in months_since(rows, 12) if r.get("value") is not None]
    cards = [
        {"key": "latest", "label": f"최신 ({day[:7]})", "value": industry_value(last.get("value"), unit), "hint": unit},
        {"key": "yoy", "label": "전년 대비", "value": signed_pct(last.get("yoy")), "tone": last.get("yoy")},
        {"key": "mom", "label": "직전 대비", "value": signed_pct(last.get("mom")), "tone": last.get("mom")},
        {"key": "avg3", "label": "최근 3기간 평균 YoY", "value": signed_pct(avg3), "tone": avg3},
    ]
    if unit == "USD":   # 금액(흐름) — 올해 누적을 작년 같은 기간과
        this_year, prev_year = day[:4], str(int(day[:4]) - 1)
        months = {str(r["date"])[5:7] for r in rows if str(r["date"])[:4] == this_year}
        now_sum = sum(r.get("value") or 0 for r in rows if str(r["date"])[:4] == this_year)
        prev_sum = sum(r.get("value") or 0 for r in rows if str(r["date"])[:4] == prev_year and str(r["date"])[5:7] in months)
        ytd = (now_sum / prev_sum - 1) * 100 if prev_sum else None
        cards.append({"key": "ytd", "label": "올해 누적 (YTD)", "value": signed_pct(ytd), "tone": ytd,
                      "hint": f"{this_year}년 {len(months)}개월 합계, 전년 같은 기간 대비"})
    else:               # 지수(수준) — 1년 평균
        vals = [r["value"] for r in valued]
        cards.append({"key": "avg12", "label": "1년 평균", "value": industry_value(sum(vals) / len(vals) if vals else None, unit),
                      "hint": unit})
    if valued:
        hi = max(valued, key=lambda r: r["value"])
        lo = min(valued, key=lambda r: r["value"])
        cards.append({"key": "range", "label": "1년 최고 · 최저",
                      "value": f"{industry_value(hi['value'], unit)} · {industry_value(lo['value'], unit)}",
                      "hint": f"최고 {str(hi['date'])[:7]} · 최저 {str(lo['date'])[:7]}"})
    return cards


def industry_dataset_rows(db: Any, run_model: Any, dataset: str, series: Optional[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """데이터셋 + 계열 → 카탈로그의 등록 모델을 한 번 부른다 (10년치, 날짜 오름차순). 모르는 계열은 첫 계열."""
    ds = (db.query(INDUSTRY_DATASETS)
          .filter(INDUSTRY_DATASETS.dataset_id == dataset, INDUSTRY_DATASETS.use_yn == "Y").one_or_none())
    if ds is None:
        raise EmptyDataError(f"없는 데이터셋: {dataset}", dataset=dataset)
    choices = (db.query(INDUSTRY_DATASET_SERIES).filter(INDUSTRY_DATASET_SERIES.dataset_id == dataset)
               .order_by(INDUSTRY_DATASET_SERIES.series_seq).all())
    if not choices:
        raise EmptyDataError(f"계열이 없는 데이터셋: {dataset}", dataset=dataset)
    chosen = next((s for s in choices if s.series_code == series), choices[0])
    meta = {"dataset": ds.dataset_id, "name": ds.name, "unit": ds.unit, "source": ds.source, "note": ds.note,
            "frequency": ds.frequency, "provider": ds.provider, "model": ds.model,
            "series": chosen.series_code, "series_label": chosen.label}
    params = {**query_string(ds.params), **query_string(chosen.series_params),
              "start_date": date(date.today().year - INDUSTRY_FETCH_YEARS, 1, 1).isoformat()}
    rows = [{"date": str(r.get("date"))[:10], "value": r.get("value"), "yoy": r.get("yoy"), "mom": r.get("mom")}
            for r in run_model(ds.provider, ds.model, **params)]
    return sorted(rows, key=lambda r: r["date"]), meta


# ── 종목 검색 ────────────────────────────────────────────
def search_rank(row: dict[str, Any], query: str) -> tuple[int, int, str]:
    """검색 결과 순서 — 코드가 같음 · 코드로 시작 · 이름으로 시작 · 이름에 들어 있음, 그 안에서 짧은 코드 먼저."""
    q = query.strip().upper()
    code, name = str(row["ticker_cd"]).upper(), str(row.get("ticker_nm") or "").upper()
    if code == q:
        rank = 0
    elif code.startswith(q):
        rank = 1
    elif name.startswith(q):
        rank = 2
    else:
        rank = 3
    return rank, len(code), code


def search_row(row: dict[str, Any]) -> dict[str, Any]:
    """마스터 행 → EquitySearch 행."""
    return {"symbol": row["ticker_cd"], "name": row.get("ticker_nm"), "exchange": row.get("exchange") or None,
            "currency": row.get("curr") or None, "country": row.get("country") or None,
            "asset_type": row.get("asset_type") or None}
