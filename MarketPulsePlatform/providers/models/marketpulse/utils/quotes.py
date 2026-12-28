"""시세 · 종목 이름 — 포트폴리오 모델과 앱의 관심종목 · 포트폴리오 · 알림 경로가 같이 쓴다.

가격은 배치가 적재한 일별 시세(mbs_in_stk_stbd)의 종목별 마지막 행이다 (실시간이 아니다 — 마지막 적재일 종가 · 등락률).
이름 · 통화는 종목 마스터(mbs_in_stbd_mst), 시세 행에 있으면 그것.
세션은 데이터 DB(DATABASE_URL)다. 없으면(None) 시세 · 이름 없이 돌려준다.
"""
from datetime import date
from typing import Any, Iterable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from MarketPulsePlatform.providers.models.marketpulse.utils.schema import MBS_IN_FX_STBD, MBS_IN_STBD_MST, MBS_IN_STK_STBD


def _f(v: Any) -> Optional[float]:
    return float(v) if v is not None else None


def normalize_code(code: Any) -> str:
    """' aapl ' → 'AAPL', '005930.KS' · 'A005930' → '005930'."""
    text = str(code or "").strip().upper()
    for suffix in (".KS", ".KQ"):
        if text.endswith(suffix) and text[:-3].isdigit():
            text = text[:-3]
    if len(text) == 7 and text[0] == "A" and text[1:].isdigit():
        text = text[1:]
    return text


def masters(db: Optional[Session], codes: Iterable[str]) -> dict[str, dict[str, Any]]:
    """종목 코드 → {name, currency, exchange, sector}. 마스터에 없는 코드는 빠진다."""
    wanted = sorted({c for c in codes if c})
    if not wanted or db is None:
        return {}
    m = MBS_IN_STBD_MST
    return {r.ticker_cd: {"name": r.ticker_nm, "currency": r.curr, "exchange": r.exchange, "sector": r.sector}
            for r in db.query(m).filter(m.ticker_cd.in_(wanted))}


def last_quotes(db: Optional[Session], codes: Iterable[str]) -> dict[str, dict[str, Any]]:
    """종목 코드 → {symbol, name, price, change_pct, currency, sector, date}. 시세가 없으면 이름만 (price None)."""
    wanted = sorted({c for c in codes if c})
    if not wanted:
        return {}
    if db is None:
        return {c: {"symbol": c, "name": None, "price": None, "change_pct": None, "currency": None, "sector": None, "date": None}
                for c in wanted}
    t = MBS_IN_STK_STBD
    last = (db.query(t.stk_cd, func.max(t.base_ymd).label("d")).filter(t.stk_cd.in_(wanted)).group_by(t.stk_cd).subquery())
    rows = {r.stk_cd: r for r in db.query(t).join(last, (t.stk_cd == last.c.stk_cd) & (t.base_ymd == last.c.d))}
    info = masters(db, wanted)
    out = {}
    for code in wanted:
        r, m = rows.get(code), info.get(code, {})
        out[code] = {
            "symbol": code, "name": (r.stk_nm if r is not None and r.stk_nm else None) or m.get("name"),
            "price": _f(r.close_price) if r is not None else None, "change_pct": _f(r.change_rate) if r is not None else None,
            "currency": (r.curr if r is not None and r.curr else None) or m.get("currency"),
            "sector": (r.sector if r is not None and r.sector else None) or m.get("sector"),
            "date": r.base_ymd.isoformat() if r is not None and r.base_ymd else None,
        }
    return out


def price_on(db: Optional[Session], code: str, day: date) -> Optional[dict[str, Any]]:
    """그날(없으면 그 앞 가장 가까운 날)의 종가 — {date, price}. 없으면 None."""
    if db is None:
        return None
    t = MBS_IN_STK_STBD
    r = (db.query(t).filter(t.stk_cd == code, t.base_ymd <= day).order_by(t.base_ymd.desc()).first())
    return {"date": r.base_ymd.isoformat(), "price": _f(r.close_price)} if r is not None and r.close_price is not None else None


def known_code(db: Optional[Session], code: str) -> bool:
    """마스터나 시세에 있는 종목 코드인가 (데이터 DB 가 없으면 따지지 않는다)."""
    if db is None:
        return True
    if db.query(MBS_IN_STBD_MST.ticker_cd).filter(MBS_IN_STBD_MST.ticker_cd == code).first():
        return True
    return db.query(MBS_IN_STK_STBD.id).filter(MBS_IN_STK_STBD.stk_cd == code).first() is not None


# ── 환율 · 가격 이력 ────────────────────────────────────────
def fx_history(db: Optional[Session], start: Optional[date] = None) -> dict[str, list[tuple[date, float]]]:
    """'USDKRW' → [(날짜, 1 USD 당 KRW)] 오래된 순. start 앞 마지막 하루도 넣는다 (앞으로 채우기용)."""
    if db is None:
        return {}
    fx = MBS_IN_FX_STBD
    out: dict[str, list[tuple[date, float]]] = {}
    q = db.query(fx.fx_cd, fx.base_ymd, fx.rate)
    if start is not None:
        first = db.query(func.max(fx.base_ymd)).filter(fx.base_ymd <= start).scalar()
        q = q.filter(fx.base_ymd >= (first or start))
    for code, day, rate in q.order_by(fx.base_ymd):
        if rate:
            out.setdefault(code, []).append((day, float(rate)))
    return out


def fx_rate(rates: dict[str, list[tuple[date, float]]], src: Optional[str], dst: Optional[str], day: Optional[date] = None) -> Optional[float]:
    """src 1단위 → dst. 같은 통화(또는 모름)면 1, 표에 없는 쌍은 None. day 가 있으면 그날(없으면 앞 가장 가까운 날) 환율."""
    if not src or not dst or src == dst:
        return 1.0

    def at(series: list[tuple[date, float]]) -> Optional[float]:
        if not series:
            return None
        if day is None:
            return series[-1][1]
        hit = None
        for d, r in series:
            if d > day:
                break
            hit = r
        return hit if hit is not None else series[0][1]

    direct = at(rates.get(f"{src}{dst}", []))
    if direct:
        return direct
    inverse = at(rates.get(f"{dst}{src}", []))
    return 1 / inverse if inverse else None


def close_history(db: Optional[Session], codes: Iterable[str], start: date) -> dict[str, list[tuple[date, float]]]:
    """종목 → [(날짜, 종가)] 오래된 순 (start 부터)."""
    wanted = sorted({c for c in codes if c})
    if db is None or not wanted:
        return {}
    t = MBS_IN_STK_STBD
    out: dict[str, list[tuple[date, float]]] = {}
    for code, day, close in (db.query(t.stk_cd, t.base_ymd, t.close_price)
                             .filter(t.stk_cd.in_(wanted), t.base_ymd >= start).order_by(t.base_ymd)):
        if close is not None:
            out.setdefault(code, []).append((day, float(close)))
    return out
