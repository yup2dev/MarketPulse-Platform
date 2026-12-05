"""실시간 — 사용자 PC 의 Fetcher(exe) 연결.

  pool.FetcherPool   사용자별 워커 목록 · core.query.LocalBridge 구현 (app.deps 가 LocalExtractor 에 꽂는다)
  접속 경로           app/api/fetcher.py 의 /ws/fetcher

서버 프로세스는 하나다 (uvicorn 워커 1). 여럿으로 늘리면 연결을 가진 프로세스로 중계(Redis pub/sub)가 필요하다.
"""
from MarketPulsePlatform.app.realtime.pool import CALL_TIMEOUT, FetcherPool, Worker, get_pool, reset_pool

__all__ = ["CALL_TIMEOUT", "FetcherPool", "Worker", "get_pool", "reset_pool"]
