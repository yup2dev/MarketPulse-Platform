"""MpResponse — 모든 조회 · command 응답의 봉투.

JSON 꼴: {"id": ..., "results": ..., "provider": ..., "warnings": ..., "chart": ..., "extra": {...}}
화면은 `res.results` 를 읽는다. extra 에는 model · params 와 캐시를 거쳤으면 cache("hit" | "miss") 가 들어간다.
"""
from typing import Any, Generic, Optional, TypeVar
from uuid import uuid4

from pydantic import BaseModel, Field

from MarketPulsePlatform.core.common.errors import MpWarning

T = TypeVar("T")


class MpResponse(BaseModel, Generic[T]):
    id: str = Field(default_factory=lambda: uuid4().hex, description="응답 ID (로그 추적용)")
    results: Optional[T] = Field(default=None, description="결과 행 (목록 또는 객체 하나)")
    provider: Optional[str] = Field(default=None, description="데이터를 준 provider")
    warnings: Optional[list[MpWarning]] = Field(default=None, description="조회 중 생긴 경고")
    chart: Optional[dict[str, Any]] = Field(default=None, description="차트 설정 (있으면)")
    extra: dict[str, Any] = Field(default_factory=dict, description="모델 이름 · 파라미터 · 캐시 여부 같은 부가 정보")

    def to_records(self) -> list[dict[str, Any]]:
        """results 를 dict 목록으로 — 계산 command 가 행을 다룰 때 쓴다."""
        if self.results is None:
            return []
        rows = self.results if isinstance(self.results, list) else [self.results]
        return [r.model_dump() if isinstance(r, BaseModel) else dict(r) for r in rows]
