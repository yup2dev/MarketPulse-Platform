"""WSJ 도우미 — ETF 등락 상위 공개 JSON (공식 문서 없음, 확인 안 됨) · 응답 → 행 (HTTP 없음).

  GET https://www.wsj.com/market-data/mutualfunds-etfs/etfmovers?id=<JSON>&type=mdc_etfmovers
      id = {"application": "WSJ", "etfMover": "leaders" | "laggards" | "mostActive", "count": N}
      → {"data": {"instruments": [{"ticker", "name", "lastPrice", "priceChange", "percentChange", "volume" …}]}}
  공식 문서가 없어 칸 이름을 문서로 확인하지 못했다 — 흔한 이름을 차례로 본다. 브라우저 User-Agent 가 없으면 막힌다.
"""
import json
from typing import Any, Optional

MOVERS_URL = "https://www.wsj.com/market-data/mutualfunds-etfs/etfmovers"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json"}
#: 모델 → WSJ etfMover 값
MOVERS = {"ETFGainers": "leaders", "ETFLosers": "laggards", "ETFActive": "mostActive"}


def movers_params(model: str, count: int) -> dict[str, str]:
    return {"id": json.dumps({"application": "WSJ", "etfMover": MOVERS[model], "count": count}, separators=(",", ":")),
            "type": "mdc_etfmovers"}


def _num(v: Any) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", ""))
    except (TypeError, ValueError):
        return None


def mover_rows(body: Any, limit: int) -> list[dict[str, Any]]:
    data = (body or {}).get("data") or {}
    items = data.get("instruments") or data.get("instrumentSets") or []
    rows = []
    for r in items:
        symbol = r.get("ticker") or r.get("symbol")
        if not symbol:
            continue
        rows.append({"symbol": symbol, "name": r.get("name") or r.get("formattedName"),
                     "price": _num(r.get("lastPrice") if r.get("lastPrice") is not None else r.get("price")),
                     "change": _num(r.get("priceChange") if r.get("priceChange") is not None else r.get("change")),
                     "change_percent": _num(r.get("percentChange") if r.get("percentChange") is not None else r.get("changePercent")),
                     "volume": _num(r.get("volume"))})
    return rows[:limit]
