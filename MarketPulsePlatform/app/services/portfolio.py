"""포트폴리오 계산 — 거래 내역 → 보유 · 손익 · 요약 · 비중 · 가치 추이. 순수 계산 (DB 는 부르는 쪽이 읽어 넘긴다).

보유 (holdings_from)   이동평균 단가. BUY 는 (수량 × 가격 + 수수료 + 세금) 만큼 원가가 늘고,
                       SELL 은 평균 단가만큼 원가를 덜어 내고 (가격 − 평균 단가) × 수량 − 비용을 실현 손익으로 쌓는다.
                       DIVIDEND 는 금액(수량 × 가격, 비용 뺌)을 실현 손익(배당)으로만 쌓는다.
                       가진 수량보다 많이 팔면 ValueError.
평가 (valued)          보유 × 마지막 적재일 종가 (종목 통화). 합계는 포트폴리오 통화로 바꿔 더한다 — 환율은 마지막 적재 값
                       (원가도 같은 환율로 바꾼다: 환차손익은 따로 보지 않는다). 환율이 없는 통화는 합계에서 빠지고 경고.
추이 (performance)     기간 안 거래일마다 Σ 그날 보유 수량 × 그날 종가(없으면 앞 값) × 그날 환율 — 투입 원가와 함께.
"""
from collections import defaultdict
from datetime import date, datetime
from typing import Any, Iterable, Optional

from MarketPulsePlatform.app.services.quotes import fx_rate

TYPES = ("BUY", "SELL", "DIVIDEND")
EPS = 1e-9


def _day(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _cost(t: dict[str, Any]) -> float:
    return float(t.get("commission") or 0) + float(t.get("tax") or 0)


def tx_dicts(transactions: Iterable[Any]) -> list[dict[str, Any]]:
    """거래 행(ORM) → 계산용 dict — to_dict 는 0 을 None 으로 바꿔서 쓰지 않는다 (가격 0 = 무상 입고)."""
    return [{"transaction_id": t.transaction_id, "ticker_cd": t.ticker_cd, "transaction_type": t.transaction_type,
             "quantity": float(t.quantity or 0), "price": float(t.price or 0), "commission": float(t.commission or 0),
             "tax": float(t.tax or 0), "transaction_date": t.transaction_date, "created_at": t.created_at} for t in transactions]


def holdings_from(transactions: Iterable[dict[str, Any]]) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """거래(날짜 순으로 정렬해 넘긴다) → ({종목: {quantity, total_cost, avg_cost}}, {종목: 실현 손익})."""
    book: dict[str, dict[str, float]] = {}
    realized: dict[str, float] = defaultdict(float)
    for t in sorted(transactions, key=lambda t: (_day(t["transaction_date"]), str(t.get("created_at") or ""))):
        code, kind = t["ticker_cd"], str(t["transaction_type"]).upper()
        qty, price = float(t["quantity"]), float(t["price"])
        h = book.setdefault(code, {"quantity": 0.0, "total_cost": 0.0})
        if kind == "BUY":
            h["quantity"] += qty
            h["total_cost"] += qty * price + _cost(t)
        elif kind == "SELL":
            if qty > h["quantity"] + EPS:
                raise ValueError(f"{code}: 보유 수량({h['quantity']:g})보다 많이 팔 수 없습니다")
            avg = h["total_cost"] / h["quantity"] if h["quantity"] else 0.0
            realized[code] += (price - avg) * qty - _cost(t)
            h["quantity"] -= qty
            h["total_cost"] -= avg * qty
            if h["quantity"] <= EPS:
                h["quantity"], h["total_cost"] = 0.0, 0.0
        elif kind == "DIVIDEND":
            realized[code] += qty * price - _cost(t)
    for h in book.values():
        h["avg_cost"] = h["total_cost"] / h["quantity"] if h["quantity"] > EPS else 0.0
    return book, dict(realized)


def valued(book: dict[str, dict[str, float]], realized: dict[str, float], quotes: dict[str, dict[str, Any]],
           rates: dict[str, list], currency: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """보유 + 시세 → (보유 행, 요약). 보유 행 = 종목 통화, 요약 = 포트폴리오 통화."""
    rows, missing_fx = [], set()
    total = {"market_value": 0.0, "total_cost": 0.0, "day_change": 0.0, "realized_pnl": 0.0}
    for code in sorted(set(book) | set(realized)):
        h = book.get(code, {"quantity": 0.0, "total_cost": 0.0, "avg_cost": 0.0})
        q = quotes.get(code, {})
        cur = q.get("currency")
        rate = fx_rate(rates, cur, currency)
        if rate is None:
            missing_fx.add(cur)
        if realized.get(code) and rate is not None:
            total["realized_pnl"] += realized[code] * rate
        if h["quantity"] <= EPS:
            continue
        price = q.get("price")
        value = h["quantity"] * price if price is not None else None
        pnl = value - h["total_cost"] if value is not None else None
        change = q.get("change_pct")
        day_change = value - value / (1 + change / 100) if value is not None and change is not None and change > -100 else None
        rows.append({
            "ticker_cd": code, "symbol": code, "name": q.get("name"), "currency": cur, "sector": q.get("sector"),
            "quantity": round(h["quantity"], 8), "avg_cost": round(h["avg_cost"], 4), "total_cost": round(h["total_cost"], 4),
            "current_price": price, "price_date": q.get("date"), "change_pct": change,
            "market_value": round(value, 4) if value is not None else None,
            "unrealized_pnl": round(pnl, 4) if pnl is not None else None,
            "unrealized_pnl_pct": round(pnl / h["total_cost"] * 100, 4) if pnl is not None and h["total_cost"] else None,
            "realized_pnl": round(realized.get(code, 0.0), 4),
            "fx_rate": rate,
        })
        if rate is not None:
            total["total_cost"] += h["total_cost"] * rate
            total["market_value"] += (value if value is not None else h["total_cost"]) * rate
            total["day_change"] += (day_change or 0.0) * rate
    mv = total["market_value"]
    for r in rows:
        base = (r["market_value"] if r["market_value"] is not None else r["total_cost"]) * (r["fx_rate"] or 0)
        r["weight"] = round(base / mv * 100, 4) if mv else None
    pnl = total["market_value"] - total["total_cost"]
    summary = {
        "currency": currency, "holdings": len(rows),
        "total_value": round(total["market_value"], 2), "total_cost": round(total["total_cost"], 2),
        "unrealized_pnl": round(pnl, 2), "unrealized_pnl_pct": round(pnl / total["total_cost"] * 100, 4) if total["total_cost"] else None,
        "realized_pnl": round(total["realized_pnl"], 2), "day_change": round(total["day_change"], 2),
        "day_change_pct": round(total["day_change"] / (mv - total["day_change"]) * 100, 4) if mv - total["day_change"] else None,
        "price_date": max((r["price_date"] for r in rows if r["price_date"]), default=None),
        "missing_fx": sorted(c for c in missing_fx if c),
    }
    return rows, summary


def allocation(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """보유 행 → 종목 · 섹터 · 통화별 비중 (%)."""
    def group(key) -> list[dict[str, Any]]:
        acc: dict[str, float] = defaultdict(float)
        for r in rows:
            acc[key(r) or "기타"] += r.get("weight") or 0.0
        return [{"label": k, "weight": round(v, 4)} for k, v in sorted(acc.items(), key=lambda kv: -kv[1])]

    return {"by_holding": group(lambda r: r.get("name") or r["symbol"]), "by_sector": group(lambda r: r.get("sector")),
            "by_currency": group(lambda r: r.get("currency"))}


def performance(transactions: list[dict[str, Any]], closes: dict[str, list[tuple[date, float]]], currencies: dict[str, Optional[str]],
                rates: dict[str, list], currency: str, start: date) -> list[dict[str, Any]]:
    """거래일마다 {date, value, cost, pnl, pnl_pct} — start 이후. 값은 포트폴리오 통화."""
    txs = sorted(transactions, key=lambda t: _day(t["transaction_date"]))
    days = sorted({d for series in closes.values() for d, _ in series if d >= start})
    last: dict[str, float] = {}
    pointer = {code: 0 for code in closes}
    out = []
    for day in days:
        upto = [t for t in txs if _day(t["transaction_date"]) <= day]
        if not upto:
            continue
        book, _ = holdings_from(upto)
        for code, series in closes.items():
            i = pointer[code]
            while i < len(series) and series[i][0] <= day:
                last[code] = series[i][1]
                i += 1
            pointer[code] = i
        value = cost = 0.0
        for code, h in book.items():
            if h["quantity"] <= EPS:
                continue
            rate = fx_rate(rates, currencies.get(code), currency, day)
            if rate is None:
                continue
            price = last.get(code)
            value += (h["quantity"] * price if price is not None else h["total_cost"]) * rate
            cost += h["total_cost"] * rate
        out.append({"date": day.isoformat(), "value": round(value, 2), "cost": round(cost, 2), "pnl": round(value - cost, 2),
                    "pnl_pct": round((value - cost) / cost * 100, 4) if cost else None})
    return out
