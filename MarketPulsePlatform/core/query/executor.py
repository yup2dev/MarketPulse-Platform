"""QueryExecutor — (provider, model, params, 키, 사용자) → MpResponse. 파이프라인은 여기 한 곳이다.

    1 [서버]   fetcher.make_query            파라미터 검증 · 정규화 (오류 422)
    2 [서버]   캐시 조회                      CachePolicy 가 허용한 조회만. hit 이면 여기서 끝 (extra.cache="hit")
    3 [target] extractor.extract              server · local(exe) · db  (실패 502 · 503)
    4 [서버]   fetcher.transform_data         행 검증 (실패 500)
    5 [서버]   MetaResult 풀기 → 빈 결과 확인(404) → 캐시 저장 → 봉투 (metadata 는 extra.metadata)

경고(add_warning)는 3 · 4단계에서 모아 응답과 캐시에 함께 싣는다.
같은 캐시 키를 동시에 채우려는 요청은 cache.lock 으로 한 줄로 세운다 — 원본 조회는 한 번, 나머지는 캐시에서 받는다.

가공용 Data (ProcessData)
    await executor.execute_process(PricePerformanceData, "yahoo", "EquityHistorical", params, ...)
    원본 조회는 execute 그대로(target · 캐시 · 경고) → 서버에서 PricePerformanceData.apply(행) → 봉투 (extra.process)

동기 · 비동기
    await executor.execute(..., mode="async")   웹 요청 (기본) — aextract_data 를 먼저
    await executor.execute(..., mode="sync")    extract_data 를 먼저 (워커 스레드에서)
    executor.execute_sync(...)                  이벤트 루프 없이 부르는 동기 API (배치 · 스크립트) — mode="sync" 로 돈다
캐시 · 경고 · 오류 처리는 어느 쪽이든 같다.
"""
import json
import logging
from typing import Any, Mapping, Optional

from pydantic import BaseModel

from MarketPulsePlatform.core.abstract.fetcher import ExtractMode, Fetcher, Target
from MarketPulsePlatform.core.abstract.process import ProcessData
from MarketPulsePlatform.core.abstract.result import MetaResult
from MarketPulsePlatform.core.common.cache import Cache, NullCache
from MarketPulsePlatform.core.common.errors import EmptyDataError, MpError, MpWarning, ProcessingError, UpstreamError
from MarketPulsePlatform.core.common.mp_response import MpResponse
from MarketPulsePlatform.core.common.sync import run_sync
from MarketPulsePlatform.core.common.warning_ctx import collect_warnings
from MarketPulsePlatform.core.query.caching import CachePolicy
from MarketPulsePlatform.core.query.extract import Extractor, ExtractRequest, default_extractors
from MarketPulsePlatform.core.query.registry import Registry

log = logging.getLogger(__name__)


class QueryExecutor:
    def __init__(
        self,
        registry: Registry,
        *,
        extractors: Optional[Mapping[Target, Extractor]] = None,
        cache: Optional[Cache] = None,
        cache_policy: Optional[CachePolicy] = None,
    ) -> None:
        self.registry = registry
        self.extractors: dict[Target, Extractor] = {**default_extractors(), **(extractors or {})}
        self.cache: Cache = cache or NullCache()
        self.cache_policy = cache_policy or CachePolicy()

    def filter_credentials(self, provider: str, credentials: Optional[dict[str, str]]) -> dict[str, str]:
        """키 전체 중 이 provider 가 선언한 키만 남긴다 (다른 provider 키가 새지 않게)."""
        allowed = set(self.registry.get(provider).credential_keys)
        return {k: v for k, v in (credentials or {}).items() if k in allowed and v}

    async def execute(
        self,
        provider: str,
        model: str,
        params: dict[str, Any],
        credentials: Optional[dict[str, str]] = None,
        *,
        user_id: Optional[str] = None,
        refresh: bool = False,
        mode: ExtractMode = "async",
    ) -> MpResponse:
        """refresh=True 면 캐시를 읽지 않고 원본을 받아 캐시를 새로 채운다 (운영자용). mode 는 가공용 Data (ProcessData)
    await executor.execute_process(PricePerformanceData, "yahoo", "EquityHistorical", params, ...)
    원본 조회는 execute 그대로(target · 캐시 · 경고) → 서버에서 PricePerformanceData.apply(행) → 봉투 (extra.process)

동기 · 비동기 단계 중 무엇을 먼저 쓸지."""
        fetcher = self.registry.fetcher(provider, model)
        req = ExtractRequest(
            provider=provider,
            model=model,
            fetcher=fetcher,
            query=fetcher.make_query(params),
            credentials=self.filter_credentials(provider, credentials),
            user_id=user_id,
            mode=mode,
            run=lambda p, m, kw: self.execute(p, m, kw, credentials, user_id=user_id),
        )
        ttl = self.cache_policy.ttl(self.registry.get(provider), fetcher)
        if ttl is None:
            return await self._run(req, params)

        key = self.cache_policy.key(provider, model, req.query)
        if not refresh and (hit := await self._from_cache(key, req, params)):
            return hit
        async with self.cache.lock(key):
            # 기다리는 사이 앞 요청이 채웠을 수 있다
            if not refresh and (hit := await self._from_cache(key, req, params)):
                return hit
            res = await self._run(req, params)
            await self.cache.set(key, _to_payload(res), ttl)
        res.extra["cache"] = "miss"
        return res

    def execute_sync(
        self,
        provider: str,
        model: str,
        params: dict[str, Any],
        credentials: Optional[dict[str, str]] = None,
        *,
        user_id: Optional[str] = None,
        refresh: bool = False,
    ) -> MpResponse:
        """동기 조회 — 이벤트 루프 없이 부른다 (배치 · 스크립트 · 노트북). extract_data 를 먼저 쓴다."""
        return run_sync(lambda: self.execute(provider, model, params, credentials, user_id=user_id, refresh=refresh, mode="sync"))

    async def execute_process(
        self,
        process: type[ProcessData],
        provider: str,
        model: str,
        params: dict[str, Any],
        credentials: Optional[dict[str, str]] = None,
        *,
        user_id: Optional[str] = None,
        refresh: bool = False,
        mode: ExtractMode = "async",
    ) -> MpResponse:
        """원본(provider · model)을 조회해 가공용 Data 로 만든다 — 가공은 언제나 이 서버에서."""
        source = await self.execute(provider, model, params, credentials, user_id=user_id, refresh=refresh, mode=mode)
        rows = source.results if isinstance(source.results, list) else [source.results]
        query = self.registry.fetcher(provider, model).make_query(params)
        try:
            results = process.apply(rows, query)
        except MpError:
            raise
        except Exception as exc:
            log.exception("%s 가공 실패 (%s/%s)", process.__name__, provider, model)
            raise ProcessingError(f"{process.__name__} 가공 실패: {exc}", provider=provider, model=model) from exc
        extra = {**source.extra, "process": process.__name__}
        return MpResponse(results=results, provider=provider, warnings=source.warnings, extra=extra)

    # ── 단계 ───────────────────────────────────────────────
    async def _run(self, req: ExtractRequest, params: dict[str, Any]) -> MpResponse:
        extractor = self.extractors[req.fetcher.target]
        with collect_warnings() as warnings:
            try:
                raw = await extractor.extract(req)
            except MpError:
                raise
            except Exception as exc:  # 데이터 소스 쪽 실패
                raise UpstreamError(f"{req.provider}/{req.model} 조회 실패: {exc}", provider=req.provider, model=req.model) from exc
            try:
                results = await req.fetcher.finish(req.query, raw)
            except MpError:
                raise
            except Exception as exc:  # 받아 온 행이 Data 모델과 맞지 않는다 — 우리 코드 쪽
                log.exception("%s/%s 결과 처리 실패", req.provider, req.model)
                raise ProcessingError(f"{req.provider}/{req.model} 결과 처리 실패: {exc}", provider=req.provider, model=req.model) from exc
        metadata = None
        if isinstance(results, MetaResult):
            results, metadata = results.result, results.metadata
        if results is None or (isinstance(results, list) and not results):
            raise EmptyDataError(provider=req.provider, model=req.model, metadata=metadata or {})
        return self._response(req, params, results, list(warnings), metadata)

    async def _from_cache(self, key: str, req: ExtractRequest, params: dict[str, Any]) -> Optional[MpResponse]:
        payload = await self.cache.get(key)
        if payload is None:
            return None
        try:
            results = _load_results(req.fetcher, payload["results"])
            warnings = [MpWarning.model_validate(w) for w in payload.get("warnings") or []]
        except Exception as exc:  # 행 모양이 바뀐 옛 캐시 등 — 버리고 원본 조회
            log.warning("캐시 값을 쓸 수 없다 — 원본 조회 (%s): %s", key, exc)
            return None
        res = self._response(req, params, results, warnings, payload.get("metadata"))
        res.extra["cache"] = "hit"
        return res

    @staticmethod
    def _response(
        req: ExtractRequest, params: dict[str, Any], results: Any, warnings: list[MpWarning], metadata: Optional[dict[str, Any]] = None,
    ) -> MpResponse:
        extra: dict[str, Any] = {"model": req.model, "params": params}
        if metadata:
            extra["metadata"] = metadata
        return MpResponse(results=results, provider=req.provider, warnings=warnings or None, extra=extra)


# ── 캐시 직렬화 ────────────────────────────────────────────
def _dump(value: Any) -> Any:
    return value.model_dump(mode="json") if isinstance(value, BaseModel) else value


def _to_payload(res: MpResponse) -> dict[str, Any]:
    results = [_dump(r) for r in res.results] if isinstance(res.results, list) else _dump(res.results)
    payload = {"results": results, "warnings": [w.model_dump() for w in res.warnings or []]}
    if res.extra.get("metadata"):
        payload["metadata"] = json.loads(json.dumps(res.extra["metadata"], default=str))
    return payload


def _load_results(fetcher: type[Fetcher], data: Any) -> Any:
    """캐시의 JSON 을 원본 조회와 같은 행 타입으로 되돌린다 — hit 과 miss 가 같은 꼴이어야 command 가 섞어 쓸 수 있다."""
    row = fetcher.row_type()
    if not (isinstance(row, type) and issubclass(row, BaseModel)):
        return data
    if isinstance(data, list):
        return [row.model_validate(d) for d in data]
    return row.model_validate(data)
