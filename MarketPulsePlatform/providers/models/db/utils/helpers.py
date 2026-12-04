"""db 도우미 — fetcher 들이 같이 쓰는 값 변환 · 조회 · 행 만들기. 테이블 정의는 utils/schema.py."""
from collections import defaultdict
from typing import Any, Optional

from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_FX_STBD, MBS_IN_INSTI_PORT_HIST, MBS_IN_STK_PROFILE

#: 스크리너 범위 조건을 걸 수 있는 지표 — 각각 <지표>_min · <지표>_max 파라미터가 생긴다
RANGE_FIELDS = (
    "market_cap", "beta", "pe_ratio", "pb_ratio", "roe", "roa", "profit_margin",
    "debt_to_equity", "current_ratio", "quick_ratio",
)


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
