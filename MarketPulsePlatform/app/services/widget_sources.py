"""위젯이 쓰는 데이터 API — (provider, model) 출처와 호출 게이트. **DB 의 위젯 행만 본다** (코드에 적어 둔 목록 없음).

위젯 종류마다 정의 모양이 달라도 출처는 여기 한 곳에서 같은 모양((provider, model) 집합)으로 뽑는다.

    사용자 정의 위젯   provider · model 칸
    기본 제공 위젯     endpoint 가 /data/{provider}/{model} 이면 그 쌍. provider 자리가 '{provider}' 면 헤더의
                      provider 선택이므로 그 모델을 주는 모든 provider. 그 밖의 endpoint(command · concepts · admin …)는
                      데이터 API(/api/data) 호출이 아니라 출처가 없다.
                      선택지가 {이름} 자리를 채우면(option_params 'src=fred&model=FredInterestRate') 선택지마다 채운 경로도,
                      옵션의 보조 요청(extra.* · tab.*.endpoint 값이 /data/… 인 것)도 출처다.

호출 허용 (settings.widget_gate · widget_gate_local):
    off      확인하지 않는다
    log      허용 밖 호출을 로그로만 남긴다 (서버 target 기본)
    enforce  허용 밖 호출을 404 api_not_registered 로 막는다 (local target 기본 — 사용자 PC 의 exe)
허용 = 기본 제공 위젯(use_yn Y) + 요청 사용자의 위젯(use_yn Y) 의 출처. 모델 이름은 provider 의 등록 이름(fetcher_dict 키).

코드로 그리는 위젯(chart-studio 등)이 부르는 데이터도 DB 의 위젯 행으로 허용된다 — 같은 데이터를 쓰는 기본 위젯 행이 있어야 한다.
사용자별 허용 집합은 프로세스 안에 캐시한다 — 위젯이 바뀌면 invalidate(). 프로세스가 여럿이면 다른 프로세스 캐시는 그대로다.
"""
import asyncio
import logging
import re
import threading
import weakref
from typing import Callable, Iterable, Optional
from urllib.parse import parse_qsl

from sqlalchemy.orm import Session, sessionmaker

from MarketPulsePlatform.app.db.orm import UserWidget
from MarketPulsePlatform.core import MpError, Registry, Target

log = logging.getLogger(__name__)

Pair = tuple[str, str]

DATA_ENDPOINT = re.compile(r"^/data/([^/?]+)/([^/?]+)")
PROVIDER_SLOT = "{provider}"
SLOT = re.compile(r"\{(\w+)\}")


class ApiNotRegisteredError(MpError):
    """내 위젯이나 기본 위젯 어디에도 없는 데이터 호출."""

    status_code = 404
    code = "api_not_registered"


def providers_of(registry: Registry, model: str) -> set[str]:
    """이 모델(등록 이름)을 주는 provider."""
    return {p.name for p in registry.providers() if model in p.fetcher_dict}


def endpoint_sources(registry: Registry, endpoint: Optional[str]) -> set[Pair]:
    """기본 제공 위젯 endpoint → 데이터 API 출처."""
    m = DATA_ENDPOINT.match((endpoint or "").strip())
    if not m:
        return set()
    provider, model = m.group(1), m.group(2)
    if provider == PROVIDER_SLOT:
        return {(p, model) for p in providers_of(registry, model)}
    if SLOT.search(provider) or SLOT.search(model):   # 선택지가 채우는 자리 — 채운 경로로 따로 본다
        return set()
    return {(provider, model)}


def sources_of(registry: Registry, widget: UserWidget) -> set[Pair]:
    """위젯 하나(UserWidget 행)의 데이터 API 출처 — endpoint · 선택지가 채운 endpoint · 옵션의 보조 요청."""
    if widget.provider and widget.model:
        return {(widget.provider, widget.model)}
    out = endpoint_sources(registry, widget.endpoint)
    for values in choice_values(widget):
        out |= endpoint_sources(registry, SLOT.sub(lambda m: values.get(m.group(1), m.group(0)), widget.endpoint or ""))
    for opt in widget.options or []:
        out |= endpoint_sources(registry, opt.opt_value)
    return out


def choice_values(widget: UserWidget) -> list[dict[str, str]]:
    """헤더 선택지마다 함께 정해지는 값 ({이름} 자리를 채운다)."""
    return [dict(parse_qsl(o.option_params, keep_blank_values=True))
            for p in widget.params or [] for o in p.options or [] if o.option_params]


def _collect(registry: Registry, widgets: Iterable[UserWidget]) -> set[Pair]:
    out: set[Pair] = set()
    for w in widgets:
        out |= sources_of(registry, w)
    return out


#: 살아 있는 게이트 — 위젯 서비스가 invalidate() 로 한꺼번에 비운다
_GATES: "weakref.WeakSet[WidgetGate]" = weakref.WeakSet()


def invalidate(user_id: Optional[str] = None) -> None:
    """위젯이 바뀌면 부른다 (services/user_widget_service). user_id 가 없으면 전부 (기본 제공 위젯이 바뀐 경우)."""
    for gate in list(_GATES):
        gate.invalidate(user_id)


class WidgetGate:
    def __init__(self, sessions: sessionmaker, registry: Callable[[], Registry], mode: str = "log",
                 local_mode: str = "enforce") -> None:
        _GATES.add(self)
        self._sessions = sessions
        self._registry = registry
        self.mode = mode
        self.local_mode = local_mode
        self._lock = threading.Lock()
        self._builtin: Optional[frozenset[Pair]] = None
        self._by_user: dict[str, frozenset[Pair]] = {}

    def mode_for(self, target: Target) -> str:
        return self.local_mode if target == Target.LOCAL else self.mode

    def invalidate(self, user_id: Optional[str] = None) -> None:
        """위젯이 바뀌면 부른다. user_id 가 없으면 전부 (기본 제공 위젯이 바뀐 경우)."""
        with self._lock:
            if user_id is None:
                self._builtin = None
                self._by_user.clear()
            else:
                self._by_user.pop(user_id, None)

    def allowed(self, user_id: Optional[str]) -> frozenset[Pair]:
        with self._lock:
            builtin, mine = self._builtin, (self._by_user.get(user_id) if user_id else frozenset())
        if builtin is None or mine is None:
            registry = self._registry()
            with self._sessions() as db:
                if builtin is None:
                    builtin = frozenset(_collect(registry, _active(db).filter(UserWidget.user_id.is_(None))))
                if mine is None:
                    mine = frozenset(_collect(registry, _active(db).filter(UserWidget.user_id == user_id)))
            with self._lock:
                self._builtin = builtin
                if user_id:
                    self._by_user[user_id] = mine
        return builtin | mine

    def check(self, user_id: Optional[str], provider: str, model: str, target: Target) -> None:
        mode = self.mode_for(target)
        if mode == "off" or (provider, model) in self.allowed(user_id):
            return
        if mode == "log":
            log.warning("[widget-gate] 위젯에 없는 데이터 호출 user=%s %s/%s (enforce 면 404)", user_id, provider, model)
            return
        raise ApiNotRegisteredError(f"'{provider}/{model}' 는 내 위젯이나 기본 위젯에 등록된 데이터가 아닙니다",
                                    provider=provider, model=model)

    def guard_for(self, user_id: Optional[str]):
        """CommandContext.guard 로 꽂을 것 — DB 를 읽을 수 있어 스레드에서 돈다."""
        async def guard(provider: str, model: str, target: Target) -> None:
            if self.mode_for(target) != "off":
                await asyncio.to_thread(self.check, user_id, provider, model, target)

        return guard


def _active(db: Session):
    return db.query(UserWidget).filter(UserWidget.use_yn == "Y")
