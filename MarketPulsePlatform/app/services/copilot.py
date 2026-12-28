"""Copilot — Claude 가 플랫폼 데이터를 도구로 조회해 답한다 (/api/copilot/chat).

Claude 를 부르는 길은 둘이다 — 사용자 키는 받지도 두지도 않는다.
    화면 패널   서버가 Claude 를 부른다: ANTHROPIC_BASE_URL(게이트웨이 · 프록시) 또는 ANTHROPIC_API_KEY(운영자 키)
    MCP        사용자 자신의 Claude 가 /api/mcp 로 도구를 부른다 (api/mcp.py) — 서버에 키가 없다. 읽기 도구만(MCP_TOOLS)

도구 (Claude 가 고른다)
    describe_model(provider, model)                   파라미터 · 응답 필드
    get_data(provider, model, params)                 /api/data/{provider}/{model} 과 같은 길 (위젯 게이트 · 관리자 전용 확인 포함)
    my_watchlists() · my_portfolios() · my_portfolio_performance() · my_alerts()   로그인 사용자의 관심종목 · 포트폴리오 · 성과 · 알림 (읽기만)
    list_widgets(query)                               화면에 넣을 수 있는 위젯 (기본 제공 + 내 위젯)
    add_widget(widget_type, w, h)                     → SSE widget — 화면(DashboardPage)이 첫 칸에 추가한다
    create_dataset_widget(title, rows, chart_hint)    → SSE widget copilot/{id} — 행은 브라우저 localStorage 에 둔다

chat_events 가 내는 이벤트 (라우터가 SSE 로 보낸다)
    text{delta} · tool{name, input} · tool_result{ok} · widget{widget_type, …} · error{message}
"""
import asyncio
import json
import logging
import time
import uuid
from collections import defaultdict, deque
from functools import lru_cache
from typing import Any, AsyncIterator, Optional

import anthropic

from MarketPulsePlatform.app.db.orm import Alert, AlertHistory, Portfolio, UserWidget, Watchlist
from MarketPulsePlatform.app.deps import credential_store, get_app_sessions, get_data_sessions, get_registry
from MarketPulsePlatform.app.services.model_schema import model_schema
from MarketPulsePlatform.providers.models.marketpulse.utils import portfolio as calc
from MarketPulsePlatform.providers.models.marketpulse.utils.quotes import fx_history, last_quotes
from MarketPulsePlatform.app.settings import Settings
from MarketPulsePlatform.core.common import MpError, RateLimitError
from MarketPulsePlatform.core.query import CommandContext

log = logging.getLogger(__name__)

MAX_TURNS = 10                 # 한 질문에 도구를 부르며 도는 최대 횟수
MAX_TOKENS = 16000             # 한 번 응답의 상한 — 패널 답은 짧다 (운영자 비용 상한)
EFFORT = "medium"
MAX_ROWS = 60                  # get_data 결과에서 모델에게 보여 줄 행 수
MAX_RESULT_CHARS = 24000       # 도구 결과 한 개의 글자 상한
MAX_DATASET_ROWS = 500
MAX_JSON_RETRIES = 2
FALLBACK_BETA = "server-side-fallback-2026-07-01"
CHART_TYPES = ("table", "line", "area", "bar", "stackedBar", "pie", "donut")

SYSTEM = """너는 MarketPulse 금융 데이터 플랫폼의 분석 도우미다. 사용자의 질문에 플랫폼 데이터를 도구로 조회해, 근거를 갖고 한국어로 답한다.

데이터
- 아래 카탈로그의 provider · 모델만 get_data 로 조회할 수 있다. 파라미터를 모르면 describe_model 로 먼저 확인한다.
- 한국 종목은 6자리 코드(005930), 미국 종목은 티커(AAPL)로 쓴다. 종목 코드를 모르면 db provider 의 검색 모델로 찾는다.
- db provider 의 시세 · 수익률은 일별 적재 값(마지막 종가)이다 — 실시간이 아니다. 기준일을 함께 밝힌다.
- 한국 재무제표 · 공시는 dart, 미국 재무제표 · 공시는 sec 이다. 종목 조건 검색은 db 의 EquityScreener 를 쓴다.
- kis 모델(EquityQuote 실시간 현재가 · EquityHistorical 차트 · StockRisk 베타 · 변동성 · 샤프 · 최대 낙폭 · AccountBalance 내 계좌 잔고)은
  사용자 PC 의 Fetcher 에서 사용자 본인 KIS 키로 돈다 — Fetcher 가 실행 중이고 키를 넣어 두었을 때만 된다.
  실패하면 Fetcher 실행과 키 설정(설정 › 증권 계좌)을 안내한다. 주문은 보낼 수 없다 (OrderPreview 는 미리보기뿐).
- 이동평균 · RSI · MACD · 볼린저는 <provider>/TechnicalSignals (원본 provider 의 EquityHistorical 파라미터를 그대로 쓴다).
- 수치는 도구 결과에서만 인용한다. 조회가 실패하거나 데이터가 없으면 그렇다고 말하고, 추정한 수치를 만들지 않는다.

답
- 패널 폭이 좁다(약 380px). 짧은 문단 · 목록 · 4열 이하의 마크다운 표로 쓴다.
- 정보 제공이지 투자 권유가 아니다. 매수 · 매도를 단정하지 말고 근거와 위험을 같이 적는다.

위젯
- 사용자가 위젯 · 차트를 원할 때만 add_widget(이미 있는 위젯) 또는 create_dataset_widget(조회 · 가공한 행)을 쓴다.
- 위젯은 사용자가 보고 있는 화면의 첫 칸에 추가된다.
"""


HOUR = 3600.0
_calls: dict[str, deque] = defaultdict(deque)


def check_quota(key: str, limit: int, now: Optional[float] = None, what: str = "Copilot 질문") -> None:
    """한 시간 창 안의 호출 수 — 넘으면 429. limit 0 = 제한 없음. key 는 사용자(패널) · mcp:사용자(MCP)."""
    if limit <= 0:
        return
    now = time.monotonic() if now is None else now
    calls = _calls[key]
    while calls and now - calls[0] > HOUR:
        calls.popleft()
    if len(calls) >= limit:
        raise RateLimitError(f"{what}은 한 시간에 {limit}번까지입니다. 잠시 뒤 다시 시도하세요.")
    calls.append(now)


# ── 카탈로그 (프롬프트 캐시 앞부분 — 프로세스가 사는 동안 같은 글자) ──────────────────
@lru_cache
def catalog_text() -> str:
    """운영자 키가 갖춰진 provider 의 서버 모델 목록 + 사용자 PC(exe)에서 도는 모델 목록 (키는 그 PC 에 — 운영자 키와 무관)."""
    registry = get_registry()
    lines, local = [], []
    for prov in sorted(registry.providers(), key=lambda p: p.name):
        desc = (prov.description or "").strip().splitlines()[0] if prov.description else ""
        local += [f"{prov.name}/{m}" for m, f in sorted(prov.fetcher_dict.items()) if str(f.target) == "local" and not f.admin_only]
        keys = prov.credential_keys
        if len(credential_store.get(keys, None)) != len(keys):
            continue
        models = sorted(m for m, f in prov.fetcher_dict.items() if str(f.target) != "local" and not f.admin_only)
        if models:
            lines.append(f"- {prov.name}: {desc}\n  {', '.join(models)}")
    out = "provider · 모델 카탈로그\n" + "\n".join(lines)
    if local:
        out += "\n\n사용자 PC 의 Fetcher 에서 도는 모델 (실행 중일 때만)\n  " + ", ".join(local)
    return out


def system_blocks(context: dict[str, Any]) -> list[dict[str, Any]]:
    """고정 부분(캐시) + 이번 요청의 화면 정보(캐시 뒤)."""
    where = [f"화면 경로: {context.get('path') or '(모름)'}"]
    if context.get("symbol"):
        where.append(f"화면에서 고른 종목: {context['symbol']}")
    return [
        {"type": "text", "text": SYSTEM + "\n" + catalog_text(), "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": "지금 사용자의 화면\n" + "\n".join(where)},
    ]


def _tool(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"name": name, "description": description, "eager_input_streaming": True,
            "input_schema": {"type": "object", "properties": properties, "required": required}}


TOOLS = [
    _tool("describe_model", "provider · 모델의 파라미터(이름 · 필수 · 기본값 · 선택지)와 응답 필드를 돌려준다.",
          {"provider": {"type": "string"}, "model": {"type": "string"}}, ["provider", "model"]),
    _tool("get_data", "모델을 조회한다. params 는 모델 파라미터 이름 → 값 (예: {\"symbol\": \"AAPL\", \"period\": \"annual\"}). "
          f"결과 행은 앞 {MAX_ROWS}개까지 보인다 — 필요하면 파라미터로 범위를 좁힌다.",
          {"provider": {"type": "string"}, "model": {"type": "string"},
           "params": {"type": "object", "description": "파라미터 이름 → 값. 목록은 쉼표로 이은 문자열도 된다"}},
          ["provider", "model"]),
    _tool("my_watchlists", "로그인 사용자의 관심종목 묶음과 종목별 마지막 종가 · 등락률.", {}, []),
    _tool("my_portfolios", "로그인 사용자의 포트폴리오 — 보유 종목 · 평가액 · 손익 · 섹터/통화 비중.", {}, []),
    _tool("my_portfolio_performance",
          "로그인 사용자 포트폴리오의 기간 성과 — 시간가중수익률(추가 매수 · 매도를 뺀 수익률) · 연 변동성 · 최대 낙폭 · "
          "벤치마크(기본: KRW 는 KODEX 200, 그 밖은 SPY) 대비 초과 수익, 그리고 날짜별 추이 일부.",
          {"portfolio": {"type": "string", "description": "포트폴리오 이름 (비우면 기본 포트폴리오)"},
           "period": {"type": "string", "enum": ["1M", "3M", "6M", "1Y", "3Y", "YTD", "ALL"], "description": "기본 3M"},
           "benchmark": {"type": "string", "description": "비교 종목 코드 (예: SPY, 069500). 'none' 이면 비교 안 함"}}, []),
    _tool("my_alerts", "로그인 사용자의 가격 알림(켜짐 · 꺼짐, 조건)과 최근 울린 알림 이력.", {}, []),
    _tool("list_widgets", "화면에 추가할 수 있는 위젯 목록. query 로 이름 · 설명 · 묶음을 거른다.",
          {"query": {"type": "string", "description": "찾을 말 (비우면 전체)"}}, []),
    _tool("add_widget", "list_widgets 의 위젯을 사용자 화면에 추가한다.",
          {"widget_type": {"type": "string"}, "w": {"type": "integer", "description": "너비 (12열 기준, 기본 6)"},
           "h": {"type": "integer", "description": "높이 (기본 5)"}}, ["widget_type"]),
    _tool("create_dataset_widget", f"조회 · 가공한 행으로 새 위젯을 만들어 화면에 추가한다 (행 {MAX_DATASET_ROWS}개까지).",
          {"title": {"type": "string"},
           "rows": {"type": "array", "items": {"type": "object"}, "description": "같은 키를 가진 행들"},
           "chart_hint": {"type": "object", "description": f"선택. type ∈ {list(CHART_TYPES)}, x_key, y_keys(숫자 칸 목록)",
                          "properties": {"type": {"type": "string", "enum": list(CHART_TYPES)}, "x_key": {"type": "string"},
                                         "y_keys": {"type": "array", "items": {"type": "string"}}}}},
          ["title", "rows"]),
]


# ── 도구 실행 ───────────────────────────────────────────────────────────────
# ── MCP — 사용자 자신의 Claude 에게 여는 도구 (읽기만) ─────────────────────────────
MCP_TOOL_NAMES = ("list_models", "describe_model", "get_data", "my_watchlists", "my_portfolios", "my_portfolio_performance", "my_alerts")
MCP_INSTRUCTIONS = """MarketPulse 금융 데이터 플랫폼 — 국내 · 미국 시세, 재무제표 · 공시(DART · SEC), 거시 지표, 내 관심종목 · 포트폴리오.

- list_models 로 provider · 모델 카탈로그를 보고, 파라미터는 describe_model 로 확인한 뒤 get_data 로 조회한다.
- 한국 종목은 6자리 코드(005930), 미국 종목은 티커(AAPL). 종목 코드를 모르면 db provider 의 검색 모델로 찾는다.
- db provider 의 시세 · 수익률은 일별 적재 값(마지막 종가)이다 — 실시간이 아니다. 기준일을 함께 밝힌다.
- 한국 재무제표 · 공시는 dart, 미국은 sec. 종목 조건 검색은 db 의 EquityScreener.
- kis 의 EquityQuote(실시간 시세) · EquityHistorical(차트) · StockRisk(베타 · 변동성 · 샤프 · 최대 낙폭) · AccountBalance(내 계좌 잔고)는
  사용자 PC 의 Fetcher 가 켜져 있고 본인 KIS 키를 넣어 두었을 때만 된다. 주문은 보낼 수 없다.
- 기술 지표(이동평균 · RSI · MACD · 볼린저)는 kis/TechnicalSignals 또는 yahoo/TechnicalSignals.
- 내 포트폴리오의 기간 수익률 · 위험(변동성 · 최대 낙폭) · 벤치마크 비교는 my_portfolio_performance, 가격 알림은 my_alerts.
- 수치는 도구 결과에서만 인용한다. 정보 제공이지 투자 권유가 아니다."""


def mcp_tools() -> list[dict[str, Any]]:
    """MCP tools/list 꼴 — inputSchema · 읽기 전용 표시."""
    by_name = {t["name"]: t for t in TOOLS}
    by_name["list_models"] = _tool("list_models", "조회할 수 있는 provider · 모델 카탈로그 (운영자 키가 갖춰진 서버 모델 + 사용자 PC Fetcher 모델).", {}, [])
    return [{"name": n, "description": by_name[n]["description"], "inputSchema": by_name[n]["input_schema"],
             "annotations": {"readOnlyHint": True, "openWorldHint": n == "get_data"}} for n in MCP_TOOL_NAMES]


class ToolInputError(ValueError):
    """도구 입력이 스키마와 맞지 않는다 (잘린 입력 포함) — is_error 결과로 돌려준다."""


def _text(v: Any, name: str, required: bool = True) -> Optional[str]:
    if v is None and not required:
        return None
    if not isinstance(v, str) or not v.strip():
        raise ToolInputError(f"{name}: 문자열이 필요합니다")
    return v.strip()


def _int(v: Any, name: str, default: int, lo: int, hi: int) -> int:
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ToolInputError(f"{name}: 숫자가 필요합니다")
    return max(lo, min(hi, int(v)))


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str, separators=(",", ":"))


def _fit(payload: dict[str, Any], rows_key: str = "rows") -> str:
    """결과를 글자 상한 안으로 — 넘치면 행을 줄인다."""
    text = _dump(payload)
    rows = payload.get(rows_key)
    while len(text) > MAX_RESULT_CHARS and isinstance(rows, list) and len(rows) > 1:
        rows = rows[: max(1, len(rows) // 2)]
        payload = {**payload, rows_key: rows, "truncated": True}
        text = _dump(payload)
    return text[:MAX_RESULT_CHARS]


def _describe(inp: dict[str, Any]) -> str:
    provider, model = _text(inp.get("provider"), "provider"), _text(inp.get("model"), "model")
    schema = model_schema(get_registry().fetcher(provider, model), dynamic=False)
    params = []
    for p in schema["params"]:
        spec = {k: p[k] for k in ("name", "kind", "required", "default", "multiple", "hint") if p.get(k) not in (None, "", [])}
        values = [o.get("value") if isinstance(o, dict) else o for o in p.get("options") or []]
        if any(v not in (None, "") for v in values):
            spec["choices"] = [v for v in values if v not in (None, "")][:40]
        params.append(spec)
    return _dump({"params": params, "fields": [f.get("name") for f in schema["fields"]]})


def _param(v: Any) -> str:
    if isinstance(v, list):
        return ",".join(str(x) for x in v)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


async def _get_data(inp: dict[str, Any], ctx: CommandContext) -> str:
    from MarketPulsePlatform.app.api.data import run_query   # api ↔ service 순환을 피해 늦게

    provider, model = _text(inp.get("provider"), "provider"), _text(inp.get("model"), "model")
    params = inp.get("params") or {}
    if not isinstance(params, dict):
        raise ToolInputError("params: 객체가 필요합니다")
    body = await run_query(provider, model, {k: _param(v) for k, v in params.items() if v is not None}, ctx)
    rows = body.get("results") or []
    rows = rows if isinstance(rows, list) else [rows]
    out = {"provider": provider, "model": model, "count": len(rows), "rows": rows[:MAX_ROWS]}
    if len(rows) > MAX_ROWS:
        out["truncated"] = True
    for k in ("warnings",):
        if body.get(k):
            out[k] = body[k]
    if body.get("extra", {}).get("ignored_params"):
        out["ignored_params"] = body["extra"]["ignored_params"]
    return _fit(out)


def _watchlists(user_id: str) -> str:
    data_factory = get_data_sessions()
    with get_app_sessions()() as db:
        lists = db.query(Watchlist).filter(Watchlist.user_id == user_id).order_by(Watchlist.created_at).all()
        codes = {i.ticker_cd for wl in lists for i in wl.items}
        if data_factory is None:
            quotes = {}
        else:
            with data_factory() as data:
                quotes = last_quotes(data, codes)
        out = [{"name": wl.name,
                "items": [{"symbol": i.ticker_cd, **{k: quotes.get(i.ticker_cd, {}).get(k)
                                                     for k in ("name", "price", "change_pct", "currency", "date")}}
                          for i in sorted(wl.items, key=lambda i: i.sort_order or 0)]}
               for wl in lists]
    return _fit({"watchlists": out}, "watchlists")


def _portfolios(user_id: str) -> str:
    data_factory = get_data_sessions()
    with get_app_sessions()() as db:
        out = []
        for p in db.query(Portfolio).filter(Portfolio.user_id == user_id).order_by(Portfolio.created_at).all():
            book, realized = calc.holdings_from(calc.tx_dicts(p.transactions))
            if data_factory is None:
                quotes, rates = {}, {}
            else:
                with data_factory() as data:
                    quotes, rates = last_quotes(data, set(book) | set(realized)), fx_history(data)
            rows, summary = calc.valued(book, realized, quotes, rates, p.currency or "KRW")
            out.append({"name": p.name, "currency": p.currency or "KRW", "summary": summary, "holdings": rows,
                        "allocation": calc.allocation(rows)})
    return _fit({"portfolios": out}, "portfolios")


def _portfolio_performance(inp: dict[str, Any], user_id: str) -> str:
    name = _text(inp.get("portfolio"), "portfolio", required=False)
    period = _text(inp.get("period"), "period", required=False) or "3M"
    benchmark = _text(inp.get("benchmark"), "benchmark", required=False)
    data_factory = get_data_sessions()
    with get_app_sessions()() as db:
        q = db.query(Portfolio).filter(Portfolio.user_id == user_id)
        ps = q.order_by(Portfolio.is_default.desc(), Portfolio.created_at).all()
        p = next((x for x in ps if x.name == name), None) if name else (ps[0] if ps else None)
        if p is None:
            return _dump({"error": "포트폴리오가 없습니다" if not name else f"'{name}' 포트폴리오가 없습니다",
                          "portfolios": [x.name for x in ps]})
        txs = calc.tx_dicts(p.transactions)
        if data_factory is None:
            series, extra = [], {"stats": None}
        else:
            with data_factory() as data:
                series, extra = calc.performance_report(data, txs, p.currency or "KRW", period, benchmark)
    step = max(1, len(series) // 30)            # 추이는 30점 안팎으로 솎는다 (마지막 날은 항상)
    sampled = series[::step] + ([series[-1]] if series and (len(series) - 1) % step else [])
    keep = ("date", "value", "cost", "twr_pct", "bench_pct")
    return _fit({"portfolio": p.name, "currency": p.currency or "KRW", **extra,
                 "rows": [{k: r.get(k) for k in keep if k in r} for r in sampled]})


def _alerts(user_id: str) -> str:
    from MarketPulsePlatform.app.services import alerts as checker

    with get_app_sessions()() as db:
        alerts = (db.query(Alert).filter(Alert.user_id == user_id, Alert.alert_type != "system")
                  .order_by(Alert.is_active.desc(), Alert.created_at.desc()).all())
        hist = (db.query(AlertHistory).join(Alert, Alert.alert_id == AlertHistory.alert_id)
                .filter(Alert.user_id == user_id).order_by(AlertHistory.triggered_at.desc()).limit(20).all())
        out = {"alerts": [{"symbol": a.ticker_cd, "condition": checker.describe(a), "active": bool(a.is_active),
                           "memo": a.message, "last_triggered": a.last_triggered} for a in alerts],
               "recent": [{"at": h.triggered_at, "message": h.message, "read": bool(h.is_sent)} for h in hist]}
    return _fit(out, "alerts")


def _widgets(user_id: Optional[str]) -> list[dict[str, Any]]:
    with get_app_sessions()() as db:
        q = db.query(UserWidget).filter(UserWidget.use_yn == "Y")
        out = []
        for w in q.filter(UserWidget.user_id.is_(None)).order_by(UserWidget.sort_seq):
            out.append({"widget_type": w.widget_id, "name": w.name, "group": w.group_name, "description": w.description})
        if user_id:
            for w in q.filter(UserWidget.user_id == user_id).order_by(UserWidget.sort_seq):
                out.append({"widget_type": f"user/{w.widget_id}", "name": w.name, "group": w.group_name or "내 위젯",
                            "description": w.description})
    return out


def _list_widgets(inp: dict[str, Any], user_id: Optional[str]) -> str:
    query = (_text(inp.get("query"), "query", required=False) or "").lower()
    rows = [w for w in _widgets(user_id)
            if not query or any(query in (w.get(k) or "").lower() for k in ("widget_type", "name", "group", "description"))]
    return _fit({"count": len(rows), "widgets": [{k: (v[:80] if isinstance(v, str) else v) for k, v in w.items() if v}
                                                 for w in rows[:80]]}, "widgets")


def _add_widget(inp: dict[str, Any], user_id: Optional[str]) -> tuple[str, dict[str, Any]]:
    widget_type = _text(inp.get("widget_type"), "widget_type")
    known = {w["widget_type"]: w for w in _widgets(user_id)}
    if widget_type not in known:
        raise ToolInputError(f"{widget_type}: 없는 위젯입니다 — list_widgets 로 확인하세요")
    event = {"widget_type": widget_type, "w": _int(inp.get("w"), "w", 6, 2, 12), "h": _int(inp.get("h"), "h", 5, 2, 12)}
    return f"'{known[widget_type]['name']}' 위젯을 화면에 추가했습니다.", event


def _dataset_widget(inp: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    title = _text(inp.get("title"), "title")[:100]
    rows = inp.get("rows")
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise ToolInputError("rows: 객체 목록이 필요합니다")
    if len(rows) > MAX_DATASET_ROWS:
        raise ToolInputError(f"rows: {MAX_DATASET_ROWS}개까지입니다")
    event: dict[str, Any] = {"widget_type": f"copilot/{uuid.uuid4().hex[:12]}", "title": title, "rows": rows, "w": 6, "h": 5}
    hint = inp.get("chart_hint")
    if isinstance(hint, dict):
        clean = {}
        if hint.get("type") in CHART_TYPES:
            clean["type"] = hint["type"]
        keys = set().union(*(r.keys() for r in rows))
        if hint.get("x_key") in keys and isinstance(hint.get("y_keys"), list):
            ys = [k for k in hint["y_keys"] if k in keys]
            if ys:
                clean.update(x_key=hint["x_key"], y_keys=ys)
        if clean:
            event["chart_hint"] = clean
    return f"'{title}' 위젯({len(rows)}행)을 화면에 추가했습니다.", event


async def run_tool(name: str, inp: Any, ctx: CommandContext) -> tuple[str, bool, Optional[dict[str, Any]]]:
    """도구 하나 → (결과 글, 오류인가, 화면에 보낼 위젯 이벤트)."""
    if not isinstance(inp, dict):
        return _dump({"INVALID_JSON": _dump(inp)}), True, None
    try:
        if name == "list_models":
            return catalog_text(), False, None
        if name == "describe_model":
            return _describe(inp), False, None
        if name == "get_data":
            return await _get_data(inp, ctx), False, None
        if name in ("my_watchlists", "my_portfolios", "my_alerts", "my_portfolio_performance"):
            if not ctx.user_id:
                return "로그인한 사용자만 볼 수 있습니다.", True, None
            if name == "my_portfolio_performance":
                return await asyncio.to_thread(_portfolio_performance, inp, ctx.user_id), False, None
            fn = {"my_watchlists": _watchlists, "my_portfolios": _portfolios, "my_alerts": _alerts}[name]
            return await asyncio.to_thread(fn, ctx.user_id), False, None
        if name == "list_widgets":
            return await asyncio.to_thread(_list_widgets, inp, ctx.user_id), False, None
        if name == "add_widget":
            text, event = await asyncio.to_thread(_add_widget, inp, ctx.user_id)
            return text, False, event
        if name == "create_dataset_widget":
            text, event = _dataset_widget(inp)
            return text, False, event
        return f"{name}: 없는 도구입니다", True, None
    except ToolInputError as e:
        return _dump({"INVALID_INPUT": str(e)}), True, None
    except MpError as e:
        return f"{getattr(e, 'code', 'error')}: {e}", True, None
    except Exception:                                  # 도구 하나의 실패로 대화를 끊지 않는다
        log.exception("copilot tool %s failed", name)
        return "도구 실행 중 오류가 났습니다.", True, None


def tool_preview(name: str, inp: Any) -> dict[str, Any]:
    """패널에 보일 도구 호출 요약 — 행 같은 큰 값은 보내지 않는다."""
    inp = inp if isinstance(inp, dict) else {}
    if name == "get_data":
        return {"path": f"/data/{inp.get('provider')}/{inp.get('model')}", "params": inp.get("params")}
    if name == "describe_model":
        return {"path": f"/data/{inp.get('provider')}/{inp.get('model')}/schema"}
    if name == "create_dataset_widget":
        return {"title": inp.get("title")}
    if name == "add_widget":
        return {"widget_type": inp.get("widget_type")}
    return {"path": name}


# ── 대화 ───────────────────────────────────────────────────────────────────
def api_error_message(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "Copilot 키가 올바르지 않습니다 — 운영자에게 알려 주세요."
    if isinstance(e, anthropic.RateLimitError):
        return "AI 서비스 호출이 많습니다. 잠시 뒤 다시 시도하세요."
    if isinstance(e, anthropic.APIStatusError):
        return f"AI 서비스 오류 ({e.status_code})"
    if isinstance(e, anthropic.APIConnectionError):
        return "AI 서비스에 연결할 수 없습니다."
    return "Copilot 처리 중 오류가 났습니다."


def make_client(settings: Settings) -> anthropic.AsyncAnthropic:
    """게이트웨이(ANTHROPIC_BASE_URL)가 있으면 그리로 — 키 대신 게이트웨이 토큰(없으면 자리표시)을 붙인다."""
    if settings.anthropic_base_url:
        if settings.anthropic_auth_token:
            return anthropic.AsyncAnthropic(base_url=settings.anthropic_base_url, auth_token=settings.anthropic_auth_token, api_key=None)
        return anthropic.AsyncAnthropic(base_url=settings.anthropic_base_url, api_key=settings.anthropic_api_key or "gateway")
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


async def chat_events(messages: list[dict[str, Any]], context: dict[str, Any], ctx: CommandContext,
                      settings: Settings, client: Optional[anthropic.AsyncAnthropic] = None) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """대화 한 번 — Claude 를 부르고, 도구를 실행해 결과를 돌려주기를 끝날 때까지 되풀이한다."""
    client = client or make_client(settings)
    convo = list(messages)
    system = system_blocks(context)
    json_retries = 0
    turn = 0
    while turn < MAX_TURNS:
        try:
            async with client.beta.messages.stream(
                model=settings.copilot_model,
                max_tokens=MAX_TOKENS,
                system=system,
                tools=TOOLS,
                messages=convo,
                output_config={"effort": EFFORT},
                cache_control={"type": "ephemeral"},
                betas=[FALLBACK_BETA],
                fallbacks="default",          # 안전 분류기가 거절하면 서버가 대체 모델로 이어 답한다
            ) as stream:
                async for event in stream:
                    if event.type == "text" and event.text:
                        yield "text", {"delta": event.text}
                response = await stream.get_final_message()
            json_retries = 0
        except ValueError:
            # 도구 입력 JSON 을 전혀 읽을 수 없을 때 (eager 입력 스트리밍) — 같은 차례를 다시 보낸다
            json_retries += 1
            if json_retries > MAX_JSON_RETRIES:
                yield "error", {"message": "AI 응답을 읽지 못했습니다. 다시 시도하세요."}
                return
            continue
        except anthropic.APIError as e:
            log.warning("copilot api error: %s", e)
            yield "error", {"message": api_error_message(e)}
            return
        turn += 1

        if response.stop_reason == "refusal":
            yield "error", {"message": "이 요청에는 답할 수 없습니다."}
            return
        if response.stop_reason == "pause_turn":
            convo.append({"role": "assistant", "content": response.content})
            continue
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            if response.stop_reason == "max_tokens":
                yield "error", {"message": "답이 길어 잘렸습니다."}
            return
        if response.stop_reason == "max_tokens":
            yield "error", {"message": "도구 입력이 잘렸습니다. 질문을 나눠 다시 시도하세요."}
            return

        results = []
        for block in tool_uses:
            yield "tool", {"name": block.name, "input": tool_preview(block.name, block.input)}
            text, is_error, widget = await run_tool(block.name, block.input, ctx)
            if widget is not None:
                yield "widget", widget
            else:
                yield "tool_result", {"ok": not is_error}
            result = {"type": "tool_result", "tool_use_id": block.id, "content": text}
            if is_error:
                result["is_error"] = True
            results.append(result)
        convo.append({"role": "assistant", "content": response.content})
        convo.append({"role": "user", "content": results})
    yield "error", {"message": "조회를 너무 많이 해서 멈췄습니다. 질문을 좁혀 주세요."}
