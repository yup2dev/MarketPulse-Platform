"""요청 하나의 실행 정보.

    CommandContext  실행기 · 키 · 사용자 · 호출 허용 확인 — FastAPI 의존성(app.deps.get_context)이 요청마다 만든다
"""
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from MarketPulsePlatform.core.abstract.fetcher import Target
from MarketPulsePlatform.core.common.mp_response import MpResponse
from MarketPulsePlatform.core.query.executor import QueryExecutor

#: 경로 호출 허용 확인 — (provider, 데이터 이름, target) 을 받고, 막으려면 MpError 를 올린다.
#: 앱이 꽂는다 (app.services.widget_sources — DB 위젯 행에 있는 데이터만). 경로 입구에서 한 번만 부른다 — ctx.query 는 보지 않는다
Guard = Callable[[str, str, Target], Awaitable[None]]


@dataclass
class CommandContext:
    executor: QueryExecutor
    credentials: dict[str, str] = field(default_factory=dict)
    user_id: Optional[str] = None
    guard: Optional[Guard] = None

    async def check(self, provider: str, name: str, target: Target) -> None:
        """경로 입구의 호출 허용 확인 — guard 가 없으면 통과."""
        if self.guard is not None:
            await self.guard(provider, name, target)

    async def query(self, provider: str, model: str, **params: Any) -> MpResponse:
        """모델을 조회한다 — 이 요청의 키 · 사용자가 자동으로 따라간다."""
        return await self.executor.execute(provider, model, params, self.credentials, user_id=self.user_id)
