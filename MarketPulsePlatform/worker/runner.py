"""요청 하나 실행 — 서버가 보낸 request 를 이 PC 에서 받아 오고, 서버로 보낼 result · error 메시지를 만든다.

키는 서버 메시지에 없다 — 이 PC 의 키 저장소(keys.KeyStore)에서 그 provider 의 키만 꺼내 fetcher 에 넘긴다.
"""
import logging
import math
from datetime import date, datetime
from typing import Any, Mapping, Optional

from MarketPulsePlatform.core.abstract.fetcher import Fetcher
from MarketPulsePlatform.core.common.errors import MpError
from MarketPulsePlatform.worker.keys import KeyStore

log = logging.getLogger(__name__)


def jsonable(v: Any) -> Any:
    """JSON 으로 보낼 수 있게 — 날짜는 ISO 문자열, NaN · 무한대는 None, numpy · pandas 값은 파이썬 값으로."""
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [jsonable(x) for x in v]
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if v is None or isinstance(v, (str, int, bool)):
        return v
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if hasattr(v, "isoformat"):            # pandas.Timestamp
        return v.isoformat()
    if hasattr(v, "item"):                 # numpy 스칼라
        return jsonable(v.item())
    return str(v)


async def run(fetchers: Mapping[str, type[Fetcher]], message: dict[str, Any], keys: Optional[KeyStore] = None) -> dict[str, Any]:
    """request → result 또는 error 메시지 (예외를 밖으로 내지 않는다)."""
    request_id = message.get("id")
    key = f"{message.get('provider')}/{message.get('model')}"
    try:
        fetcher = fetchers.get(key)
        if fetcher is None:
            raise MpError(f"이 Fetcher 가 모르는 모델입니다: {key}", status_code=503, code="fetcher_outdated")
        query = fetcher.make_query(dict(message.get("query") or {}))
        credentials = keys.credentials(str(message.get("provider"))) if keys is not None else None
        data = await fetcher.run_extract(query, credentials, mode="sync")
        return {"type": "result", "id": request_id, "data": jsonable(data)}
    except MpError as exc:
        return {"type": "error", "id": request_id, "error": {"status_code": exc.status_code, **jsonable(exc.to_body())}}
    except Exception as exc:   # 소스 라이브러리(yfinance …) 오류 — 서버에는 upstream_error 로
        log.exception("%s 실패", key)
        return {"type": "error", "id": request_id,
                "error": {"status_code": 502, "code": "upstream_error", "message": f"{key}: {exc}"}}
