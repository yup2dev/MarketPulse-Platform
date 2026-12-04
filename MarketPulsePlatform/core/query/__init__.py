"""조회 실행 — provider 를 모으고(Registry) 단계대로 돌린다(QueryExecutor).

    registry.py      Registry           providers/models/<이름>/ 폴더의 provider · process_models 의 가공용 Data 를 모은다 (from_package)
    extract.py       Extractor          받아 오기를 target 에 맞는 곳에서 — Server · Local(통로) · Db(세션)
    caching.py       CachePolicy        캐시 허용 provider · TTL · 캐시 키
    executor.py      QueryExecutor      파이프라인: 쿼리 → 캐시 → 받아 오기 → 행 검증 → 캐시 저장 → 봉투 · 가공용 Data(execute_process)
    context.py       CommandContext     요청 하나의 실행기 · 키 · 사용자 · 호출 허용 확인
    router.py        include_routers    패키지 아래 모듈의 APIRouter 를 앱에 붙인다
경로: 등록된 모델마다 /api/data/{provider}/{모델} 이 저절로 생긴다 (app/api/data.py).
"""
from MarketPulsePlatform.core.query.caching import CachePolicy
from MarketPulsePlatform.core.query.context import CommandContext, Guard
from MarketPulsePlatform.core.query.executor import QueryExecutor
from MarketPulsePlatform.core.query.extract import (
    DbExtractor, Extractor, ExtractRequest, LocalBridge, LocalExtractor, ServerExtractor,
)
from MarketPulsePlatform.core.query.registry import Registry
from MarketPulsePlatform.core.query.router import include_routers

__all__ = [
    "CachePolicy", "CommandContext", "Guard", "QueryExecutor",
    "DbExtractor", "Extractor", "ExtractRequest", "LocalBridge", "LocalExtractor", "ServerExtractor",
    "Registry", "include_routers",
]
