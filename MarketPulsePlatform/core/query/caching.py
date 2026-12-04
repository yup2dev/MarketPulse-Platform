"""캐시 정책 — 어떤 조회를 얼마나 캐시할지, 캐시 키는 무엇인지. (저장소는 core.common.cache)

캐시 대상 = 아래 셋을 모두 만족하는 조회
  1. provider 가 허용 목록에 있다 — 운영 설정 CACHE_PROVIDERS.
     약관상 결과를 사용자끼리 나눠도 되는 provider 만 넣는다 (운영자 키로 받은 FRED 결과를 다른 사용자에게도 주게 된다).
  2. fetcher 가 서버에서 받아 온다 (target=server). local 은 그 사용자 PC 결과, db 는 이미 DB 라 캐시하지 않는다.
  3. TTL 이 있다 — fetcher.cache_ttl, 없으면 provider.cache_ttl. 0 이면 캐시하지 않는다.

캐시 키 = <prefix>:<provider>:<model>:<정규화한 쿼리의 해시>
  - transform_query 뒤의 값으로 만든다 → 별칭만 다른 요청(symbol / series_id), 파라미터 순서가 다른 요청이 같은 키
  - 키(credential) 값은 넣지 않는다 — 캐시 키로 키가 새지 않는다
  - prefix 의 버전(mp:v1)을 올리면 이전 캐시를 한 번에 버린다 (행 모양을 바꿨을 때)
"""
import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from MarketPulsePlatform.core.abstract.fetcher import Fetcher, Target
from MarketPulsePlatform.core.abstract.models import QueryParams
from MarketPulsePlatform.core.abstract.provider import Provider


@dataclass(frozen=True)
class CachePolicy:
    #: 캐시를 허용한 provider 이름 — 비어 있으면 아무것도 캐시하지 않는다
    providers: frozenset[str] = frozenset()
    prefix: str = "mp:v1"

    def ttl(self, provider: Provider, fetcher: type[Fetcher]) -> Optional[int]:
        """캐시할 시간(초). 캐시하지 않으면 None."""
        if provider.name not in self.providers or fetcher.target is not Target.SERVER:
            return None
        ttl = fetcher.cache_ttl if fetcher.cache_ttl is not None else provider.cache_ttl
        return ttl if ttl and ttl > 0 else None

    def key(self, provider: str, model: str, query: QueryParams) -> str:
        body = json.dumps(query.model_dump(mode="json", exclude_none=True), sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(body.encode()).hexdigest()[:32]
        return f"{self.prefix}:{provider}:{model}:{digest}"
