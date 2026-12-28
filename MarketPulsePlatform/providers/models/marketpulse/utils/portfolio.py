"""포트폴리오 계산 — 거래 내역 → 보유 · 손익 · 요약 · 비중 · 가치 추이. 순수 계산 (DB 는 부르는 쪽이 읽어 넘긴다)
— 맨 아래 '조회'만 DB 를 읽는다 (Portfolio* 모델의 extract).

보유 (holdings_from)   이동평균 단가. BUY 는 (수량 × 가격 + 수수료 + 세금) 만큼 원가가 늘고,
                       SELL 은 평균 단가만큼 원가를 덜어 내고 (가격 − 평균 단가) × 수량 − 비용을 실현 손익으로 쌓는다.
                       DIVIDEND 는 금액(수량 × 가격, 비용 뺌)을 실현 손익(배당)으로만 쌓는다.
                       가진 수량보다 많이 팔면 ValueError.
평가 (valued)          보유 × 마지막 적재일 종가 (종목 통화). 합계는 포트폴리오 통화로 바꿔 더한다 — 환율은 마지막 적재 값
                       (원가도 같은 환율로 바꾼다: 환차손익은 따로 보지 않는다). 환율이 없는 통화는 합계에서 빠지고 경고.
추이 (performance)     기간 안 거래일마다 Σ 그날 보유 수량 × 그날 종가(없으면 앞 값) × 그날 환율 — 투입 원가와 함께.
                       twr_pct 는 시간가중수익률(누적 %) — 사고판 돈(현금 흐름)을 빼고 잰 수익률이라 추가 매수가 수익처럼 보이지 않는다.
                       하루 수익률 = (오늘 가치 − 그날 흐름) / 어제 가치 − 1. 흐름: BUY +(금액 + 비용), SELL −(금액 − 비용), DIVIDEND −(금액 − 비용).
보고서 (performance_report)  위 셋을 묶는다 — 시세 · 환율 이력을 읽는다 (PortfolioPerformance · Copilot 이 같이 쓴다).
위험 (risk_stats)      twr 기준 누적 수익률 · 연환산 변동성(일간 표준편차 × √252) · 최대 낙폭, 벤치마크(종목 종가) 같은 기간 수익률 · 초과 수익.
"""
import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

from MarketPulsePlatform.core.common.errors import NotFoundError
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import close_history, fx_history, fx_rate, last_quotes, normalize_code
from MarketPulsePlatform.providers.models.marketpulse.utils.schema import UserPortfolio

PERIODS = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 3 * 365}
#: 벤치마크를 고르지 않았을 때 — 포트폴리오 통화별 (일별 적재 종목 중 지수 ETF)
DEFAULT_BENCHMARK = {"KRW": "069500"}
FALLBACK_BENCHMARK = "SPY"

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
    """거래일마다 {date, value, cost, pnl, pnl_pct, twr_pct, drawdown_pct} — start 이후. 값은 포트폴리오 통화."""
    txs = sorted(transactions, key=lambda t: _day(t["transaction_date"]))
    days = sorted({d for series in closes.values() for d, _ in series if d >= start})
    last: dict[str, float] = {}
    pointer = {code: 0 for code in closes}
    out = []
    prev_value, growth, peak, seen = 0.0, 1.0, 1.0, 0
    for day in days:
        upto = [t for t in txs if _day(t["transaction_date"]) <= day]
        if not upto:
            continue
        flow = sum(_flow(t, rates, currencies, currency) for t in upto[seen:])
        seen = len(upto)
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
        if prev_value > EPS:
            growth *= (value - flow) / prev_value
        prev_value = value
        peak = max(peak, growth)
        out.append({"date": day.isoformat(), "value": round(value, 2), "cost": round(cost, 2), "pnl": round(value - cost, 2),
                    "pnl_pct": round((value - cost) / cost * 100, 4) if cost else None, "twr_pct": round((growth - 1) * 100, 4),
                    "drawdown_pct": round((growth / peak - 1) * 100, 4) if peak > EPS else None})
    return out


def _flow(t: dict[str, Any], rates: dict[str, list], currencies: dict[str, Optional[str]], currency: str) -> float:
    """거래 하나가 포트폴리오에 넣은(+) · 뺀(−) 돈 — 포트폴리오 통화, 거래일 환율. 환율이 없으면 0 (가치에서도 빠진다)."""
    rate = fx_rate(rates, currencies.get(t["ticker_cd"]), currency, _day(t["transaction_date"]))
    if rate is None:
        return 0.0
    amount = float(t["quantity"]) * float(t["price"])
    kind = str(t["transaction_type"]).upper()
    if kind == "BUY":
        return (amount + _cost(t)) * rate
    return -(amount - _cost(t)) * rate     # SELL · DIVIDEND — 돈이 포트폴리오 밖으로 나간다


def with_benchmark(rows: list[dict[str, Any]], closes: list[tuple[date, float]]) -> list[dict[str, Any]]:
    """행마다 bench_pct — 벤치마크 종가(그날 없으면 앞 값)의 첫 행 대비 누적 %. 첫 행 전 값이 없으면 None."""
    if not rows or not closes:
        return rows
    out, i, last, base = [], 0, None, None
    for r in rows:
        day = _day(r["date"])
        while i < len(closes) and closes[i][0] <= day:
            last = closes[i][1]
            i += 1
        if base is None and last:
            base = last
        out.append({**r, "bench_pct": round((last / base - 1) * 100, 4) if base and last else None})
    return out


def risk_stats(rows: list[dict[str, Any]]) -> dict[str, Optional[float]]:
    """performance(+ with_benchmark) 행 → 누적 수익률 · 변동성 · 최대 낙폭 · 벤치마크 · 초과 수익 (모두 %)."""
    growth = [1 + (r.get("twr_pct") or 0) / 100 for r in rows]
    if len(growth) < 2:
        return {"return_pct": None, "volatility_pct": None, "max_drawdown_pct": None, "benchmark_pct": None, "excess_pct": None}
    daily = [b / a - 1 for a, b in zip(growth, growth[1:]) if a > EPS]
    vol = None
    if len(daily) >= 2:
        mean = sum(daily) / len(daily)
        vol = math.sqrt(sum((x - mean) ** 2 for x in daily) / (len(daily) - 1)) * math.sqrt(252) * 100
    peak, mdd = growth[0], 0.0
    for g in growth:
        peak = max(peak, g)
        mdd = min(mdd, g / peak - 1)
    ret = (growth[-1] / growth[0] - 1) * 100
    bench = next((r.get("bench_pct") for r in reversed(rows) if r.get("bench_pct") is not None), None)
    first_bench = next((r.get("bench_pct") for r in rows if r.get("bench_pct") is not None), None)
    bench_ret = ((1 + bench / 100) / (1 + first_bench / 100) - 1) * 100 if bench is not None and first_bench is not None else None
    r2 = lambda v: round(v, 2) if v is not None else None  # noqa: E731
    return {"return_pct": r2(ret), "volatility_pct": r2(vol), "max_drawdown_pct": r2(mdd * 100), "benchmark_pct": r2(bench_ret),
            "excess_pct": r2(ret - bench_ret) if bench_ret is not None else None}


def period_start(period: str, transactions: list[dict[str, Any]], today: Optional[date] = None) -> date:
    """1M · 3M · 6M · 1Y · 3Y · YTD · ALL(첫 거래일) → 시작일. 모르는 값은 1M."""
    today = today or date.today()
    p = (period or "").upper()
    if p == "YTD":
        return date(today.year, 1, 1)
    if p == "ALL":
        return min((_day(t["transaction_date"]) for t in transactions), default=today)
    return today - timedelta(days=PERIODS.get(p, 30))


def performance_report(data: Any, transactions: list[dict[str, Any]], currency: str, period: str,
                       benchmark: Optional[str] = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(추이 행, extra) — extra = {period, start, benchmark, stats}. benchmark 비우면 통화별 기본, 'none' 이면 비교 안 함."""
    start = period_start(period, transactions)
    codes = {t["ticker_cd"] for t in transactions if t["transaction_type"] != "DIVIDEND"}
    closes = close_history(data, codes, start - timedelta(days=10))
    currencies = {c: q.get("currency") for c, q in last_quotes(data, codes).items()}
    series = performance(transactions, closes, currencies, fx_history(data, start), currency, start)
    bench = (benchmark or "").strip()
    bench = None if bench.lower() == "none" else normalize_code(bench or DEFAULT_BENCHMARK.get(currency, FALLBACK_BENCHMARK))
    if bench and series:
        series = with_benchmark(series, close_history(data, {bench}, start - timedelta(days=10)).get(bench, []))
    return series, {"period": (period or "").upper(), "start": start.isoformat(), "benchmark": bench, "stats": risk_stats(series)}


# ── 조회 (Portfolio* 모델의 extract) ─────────────────────────
#: 거래 종류 → (표시 이름, 꼬리표 색)
TX_LABELS = {"BUY": ("매수", "up"), "SELL": ("매도", "down"), "DIVIDEND": ("배당", "accent")}


def user_portfolio(db: Any, user_id: str, portfolio_id: Optional[str]) -> Optional[UserPortfolio]:
    """내 포트폴리오 하나 — id 를 비우면 기본(없으면 첫) 포트폴리오, 하나도 없으면 None. 남의 것 · 없는 id 는 404."""
    mine = db.query(UserPortfolio).filter(UserPortfolio.user_id == user_id)
    if not portfolio_id:
        return mine.order_by(UserPortfolio.is_default.desc(), UserPortfolio.created_at).first()
    p = mine.filter(UserPortfolio.portfolio_id == portfolio_id).first()
    if p is None:
        raise NotFoundError("포트폴리오를 찾을 수 없습니다")
    return p


def portfolio_valued(db: Any, p: UserPortfolio) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(보유 행 — 비중 큰 순, 요약). 보유 행에 포트폴리오 통화로 바꾼 평가액(base_value · base_currency)을 붙인다."""
    currency = p.currency or "KRW"
    book, realized = holdings_from(tx_dicts(p.transactions))
    rows, summary = valued(book, realized, last_quotes(db, set(book) | set(realized)), fx_history(db), currency)
    for r in rows:
        value = r["market_value"] if r["market_value"] is not None else r["total_cost"]
        r["base_value"] = round(value * r["fx_rate"], 2) if r["fx_rate"] is not None else None
        r["base_currency"] = currency
    return sorted(rows, key=lambda r: -(r["weight"] or 0)), summary


def portfolio_summary(db: Any, user_id: str, portfolio_id: Optional[str]) -> list[dict[str, Any]]:
    p = user_portfolio(db, user_id, portfolio_id)
    return [{"portfolio_id": p.portfolio_id, "name": p.name, **portfolio_valued(db, p)[1]}] if p else []


def portfolio_holdings(db: Any, user_id: str, portfolio_id: Optional[str]) -> list[dict[str, Any]]:
    p = user_portfolio(db, user_id, portfolio_id)
    return portfolio_valued(db, p)[0] if p else []


def portfolio_allocation(db: Any, user_id: str, portfolio_id: Optional[str], by: str) -> list[dict[str, Any]]:
    p = user_portfolio(db, user_id, portfolio_id)
    return allocation(portfolio_valued(db, p)[0])[f"by_{by}"] if p else []


def portfolio_performance(db: Any, user_id: str, portfolio_id: Optional[str], period: str,
                          benchmark: Optional[str]) -> dict[str, Any]:
    """{"rows": 추이, "metadata": {period, start, benchmark, benchmark_name, stats}}."""
    p = user_portfolio(db, user_id, portfolio_id)
    if p is None:
        return {"rows": [], "metadata": {}}
    rows, extra = performance_report(db, tx_dicts(p.transactions), p.currency or "KRW", period, benchmark)
    code = extra["benchmark"]
    return {"rows": rows, "metadata": {**extra, "benchmark_name": (last_quotes(db, {code})[code]["name"] or code) if code else None}}


def portfolio_transactions(db: Any, user_id: str, portfolio_id: Optional[str]) -> list[dict[str, Any]]:
    """거래 — 최근 순. _type · _tone 은 화면의 꼬리표."""
    p = user_portfolio(db, user_id, portfolio_id)
    if p is None:
        return []
    txs = sorted(p.transactions, key=lambda t: (t.transaction_date, t.created_at or datetime.min), reverse=True)
    info = last_quotes(db, {t.ticker_cd for t in txs})
    out = []
    for t in txs:
        label, tone = TX_LABELS.get(t.transaction_type, (t.transaction_type, None))
        num = {k: float(getattr(t, k) or 0) for k in ("quantity", "price", "commission", "tax", "total_amount")}
        out.append({"transaction_id": t.transaction_id, "portfolio_id": p.portfolio_id, "symbol": t.ticker_cd,
                    "name": info[t.ticker_cd]["name"] or t.ticker_cd, "currency": info[t.ticker_cd]["currency"],
                    "transaction_type": t.transaction_type, "transaction_date": _day(t.transaction_date), **num,
                    "notes": t.notes, "_type": label, "_tone": tone})
    return out
