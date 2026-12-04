"""MetaResult — 행과 함께 '표 전체에 대한 정보' 를 돌려줄 때 (통계표 이름 · 단위 · 최종 갱신일 · 적재 여부 …).

transform_data 가 MetaResult 를 돌려주면 실행기가 풀어서
    results          ← result
    extra.metadata   ← metadata
에 담는다. 캐시에도 같이 저장된다. 행마다 다른 값은 metadata 가 아니라 행에 둔다.
"""
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class MetaResult(Generic[T]):
    result: T
    metadata: dict[str, Any] = field(default_factory=dict)
