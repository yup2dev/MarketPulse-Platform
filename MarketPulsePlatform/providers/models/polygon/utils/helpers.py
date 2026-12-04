"""Polygon.io 도우미 — URL · 페이지 넘기기 · 응답 → 행.

공식 문서: https://polygon.io/docs/rest (키는 쿼리 apiKey)
  뉴스          GET /v2/reference/news?ticker=&published_utc.gte=&order=desc&limit= → {results: [{title, article_url, published_utc,
                    publisher: {name}, tickers: [], description, insights: [{ticker, sentiment}]}], next_url}
  재무          GET /vX/reference/financials?ticker=&timeframe=quarterly|annual&limit= → {results: [{end_date, filing_date,
                    fiscal_period, fiscal_year, financials: {income_statement: {basic_earnings_per_share: {value}, …}}}]}
  옵션 체인      GET /v3/snapshot/options/{기초자산}?expiration_date=&limit=250 → {results: [{details: {ticker, contract_type,
                    expiration_date, strike_price}, day: {close, volume}, last_quote: {bid, ask}, greeks: {…},
                    implied_volatility, open_interest}], next_url}
  공매도 잔고    GET /stocks/v1/short-interest?ticker=&sort=settlement_date.desc&limit= → {results: [{settlement_date,
                    short_interest, avg_daily_volume, days_to_cover}]}
  기술 지표      GET /v1/indicators/{sma|ema|rsi|macd}/{종목}?timespan=&window=&series_type=&timestamp.gte=&limit=
                    → {results: {values: [{timestamp(ms), value, signal, histogram}]}}
  호가          GET /v3/quotes/{종목}?order=desc&limit= (NBBO 이력) · /v2/snapshot/locale/us/markets/stocks/tickers/{종목} (lastQuote)
  내부자 거래    GET /v1/reference/insider-transactions?ticker= — MarketPulse 가 쓰던 경로 (공개 문서로 확인 안 됨)
  next_url 에는 apiKey 가 없다 — 다음 페이지를 부를 때 다시 붙인다.
"""
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import UpstreamError

BASE_URL = "https://api.polygon.io"
NEWS_URL = f"{BASE_URL}/v2/reference/news"
FINANCIALS_URL = f"{BASE_URL}/vX/reference/financials"
OPTIONS_URL = BASE_URL + "/v3/snapshot/options/{symbol}"
SHORT_INTEREST_URL = f"{BASE_URL}/stocks/v1/short-interest"
INDICATOR_URL = BASE_URL + "/v1/indicators/{indicator}/{symbol}"
QUOTES_URL = BASE_URL + "/v3/quotes/{symbol}"
SNAPSHOT_URL = BASE_URL + "/v2/snapshot/locale/us/markets/stocks/tickers/{symbol}"
INSIDER_URL = f"{BASE_URL}/v1/reference/insider-transactions"
#: 페이지를 너무 많이 넘기지 않는다
MAX_PAGES = 20


def check(body: Any) -> dict[str, Any]:
    """status ERROR · NOT_AUTHORIZED 는 예외로."""
    if not isinstance(body, dict):
        return {}
    if str(body.get("status", "")).upper() in ("ERROR", "NOT_AUTHORIZED"):
        raise UpstreamError(f"Polygon: {body.get('error') or body.get('message') or body.get('status')}", provider="polygon")
    return body


async def get_all(url: str, params: dict[str, Any], api_key: str, limit: int) -> list[dict[str, Any]]:
    """results 를 next_url 따라 limit 개까지 모은다 (페이지는 MAX_PAGES 까지)."""
    out: list[dict[str, Any]] = []
    body = check(await http.amake_json_request(url, params={**params, "apiKey": api_key}, timeout=30))
    for _ in range(MAX_PAGES):
        out += body.get("results") or []
        next_url = body.get("next_url")
        if len(out) >= limit or not next_url:
            break
        body = check(await http.amake_json_request(next_url, params={"apiKey": api_key}, timeout=30))
    return out[:limit]


def ms_to_iso(ms: Any) -> Optional[str]:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


# ── 뉴스 ──────────────────────────────────────────────────
def news_rows(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in results:
        if not r.get("title") or not r.get("published_utc"):
            continue
        insights = r.get("insights") or []
        out.append({
            "date": r["published_utc"], "title": r["title"], "url": r.get("article_url"),
            "source": (r.get("publisher") or {}).get("name"), "symbols": ",".join(r.get("tickers") or []) or None,
            "text": r.get("description"), "author": r.get("author"), "image_url": r.get("image_url"),
            "keywords": ",".join(r.get("keywords") or []) or None,
            "sentiment": ",".join(f"{i.get('ticker')}:{i.get('sentiment')}" for i in insights if i.get("sentiment")) or None,
            "id": r.get("id"),
        })
    return out


# ── EPS (재무 보고서에서) ─────────────────────────────────────
def _value(section: dict[str, Any], key: str) -> Optional[float]:
    v = (section.get(key) or {}).get("value")
    return float(v) if isinstance(v, (int, float)) else None


def eps_rows(symbol: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in results:
        income = (r.get("financials") or {}).get("income_statement") or {}
        year = r.get("fiscal_year")
        out.append({
            "symbol": symbol, "period_ending": r.get("end_date"), "fiscal_period": r.get("fiscal_period") or None,
            "fiscal_year": int(year) if str(year or "").isdigit() else None,
            "eps_actual": _value(income, "basic_earnings_per_share"), "eps_diluted": _value(income, "diluted_earnings_per_share"),
            "revenue": _value(income, "revenues"), "net_income": _value(income, "net_income_loss"),
            "operating_income": _value(income, "operating_income_loss"), "gross_profit": _value(income, "gross_profit"),
            "filing_date": r.get("filing_date"),
        })
    return out


# ── 옵션 체인 ──────────────────────────────────────────────
def option_rows(symbol: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in results:
        d, day, quote, greeks = r.get("details") or {}, r.get("day") or {}, r.get("last_quote") or {}, r.get("greeks") or {}
        if not d.get("ticker") or d.get("strike_price") is None or not d.get("expiration_date"):
            continue
        out.append({
            "underlying_symbol": (r.get("underlying_asset") or {}).get("ticker") or symbol, "contract_symbol": d["ticker"],
            "expiration": d["expiration_date"], "strike": d["strike_price"], "option_type": d.get("contract_type"),
            "bid": quote.get("bid"), "ask": quote.get("ask"), "last_price": day.get("close"), "volume": day.get("volume"),
            "open_interest": r.get("open_interest"), "implied_volatility": r.get("implied_volatility"),
            "delta": greeks.get("delta"), "gamma": greeks.get("gamma"), "theta": greeks.get("theta"), "vega": greeks.get("vega"),
            "exercise_style": d.get("exercise_style"), "change_percent": day.get("change_percent"),
            "underlying_price": (r.get("underlying_asset") or {}).get("price"),
        })
    return out


# ── 공매도 잔고 ────────────────────────────────────────────
def short_interest_rows(symbol: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"symbol": r.get("ticker") or symbol, "settlement_date": r["settlement_date"], "short_interest": r.get("short_interest"),
             "avg_daily_volume": r.get("avg_daily_volume"), "days_to_cover": r.get("days_to_cover")}
            for r in results if r.get("settlement_date")]


# ── 기술 지표 ──────────────────────────────────────────────
def indicator_rows(symbol: str, indicator: str, body: Any) -> list[dict[str, Any]]:
    values = ((check(body).get("results") or {}).get("values")) or []
    out = []
    for v in values:
        when = ms_to_iso(v.get("timestamp"))
        if when:
            out.append({"symbol": symbol, "date": when, "indicator": indicator, "value": v.get("value"),
                        "signal": v.get("signal"), "histogram": v.get("histogram")})
    return sorted(out, key=lambda r: r["date"])


# ── 호가 — NBBO 이력을 가격 단계로 묶는 근사 (Polygon REST 에 주식 L2 호가는 없다) ───────
def tick_size(price: float) -> float:
    """미국 주식 호가 단위 — 1달러 이상 0.01, 미만 0.0001."""
    return 0.01 if price >= 1 else 0.0001


def book_from_quotes(symbol: str, quotes: list[dict[str, Any]], depth: int) -> list[dict[str, Any]]:
    """최신순 NBBO 목록 → 가격 단계별 최대 수량 (bid 높은 순 · ask 낮은 순 depth 개)."""
    if not quotes:
        return []
    tick = tick_size(quotes[0].get("ask_price") or quotes[0].get("bid_price") or 100.0)
    levels: dict[str, dict[float, float]] = {"bid": defaultdict(float), "ask": defaultdict(float)}
    for q in quotes:
        for side in ("bid", "ask"):
            price, size = q.get(f"{side}_price") or 0, q.get(f"{side}_size") or 0
            if price > 0 and size > 0:
                level = round(round(price / tick) * tick, 6)
                levels[side][level] = max(levels[side][level], size)
    rows = []
    for side, reverse in (("bid", True), ("ask", False)):
        for i, (price, size) in enumerate(sorted(levels[side].items(), reverse=reverse)[:depth], start=1):
            rows.append({"symbol": symbol, "side": side, "level": i, "price": price, "size": size, "source": "quotes"})
    return rows


def book_from_snapshot(symbol: str, body: Any) -> list[dict[str, Any]]:
    """스냅샷 lastQuote → 최우선 호가 한 단계씩."""
    last = ((check(body).get("ticker") or {}).get("lastQuote")) or {}
    rows = []
    for side, price_key, size_key in (("bid", "p", "s"), ("ask", "P", "S")):
        if last.get(price_key):
            rows.append({"symbol": symbol, "side": side, "level": 1, "price": last[price_key], "size": last.get(size_key),
                         "source": "snapshot"})
    return rows


# ── 내부자 거래 ────────────────────────────────────────────
def insider_rows(symbol: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """응답 칸 이름이 문서로 확인되지 않아 흔한 이름을 차례로 본다."""
    def pick(r: dict[str, Any], *keys: str) -> Any:
        return next((r.get(k) for k in keys if r.get(k) not in (None, "")), None)

    out = []
    for r in results:
        shares, price = pick(r, "securities_transacted", "shares"), pick(r, "transaction_price", "price")
        value = pick(r, "transaction_value", "value")
        if value is None and isinstance(shares, (int, float)) and isinstance(price, (int, float)):
            value = shares * price
        out.append({
            "symbol": symbol, "transaction_date": pick(r, "transaction_date"), "owner_name": pick(r, "owner_name", "insider_name", "name"),
            "owner_title": pick(r, "owner_title", "title"), "transaction_type": pick(r, "transaction_type", "transaction_code"),
            "shares": shares, "value": value, "price": price, "filing_date": pick(r, "filing_date"),
            "acquisition_or_disposition": pick(r, "acquisition_or_disposition"),
            "shares_owned_after": pick(r, "securities_owned", "shares_owned_after"),
        })
    return out
