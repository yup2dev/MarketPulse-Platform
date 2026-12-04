"""Fetcher — TET(Transform · Extract · Transform). 조회 한 번을 단계로 나누고, provider 는 단계를 staticmethod 로 쓴다.

    class FredSeriesFetcher(ApiFetcher[FredSeriesQueryParams, list[FredSeriesData]]):

        @staticmethod
        def transform_query(params: dict[str, Any]) -> FredSeriesQueryParams:
            return FredSeriesQueryParams(**params)

        @staticmethod
        async def aextract_data(query: FredSeriesQueryParams, credentials: dict[str, str] | None, **kwargs: Any) -> dict:
            return await http.amake_json_request(...)

        @staticmethod
        def transform_data(query: FredSeriesQueryParams, data: dict, **kwargs: Any) -> list[FredSeriesData]:
            return [FredSeriesData.model_validate(d) for d in data["observations"]]

    단계              메서드                                어디서 도는가
    ───────────────  ────────────────────────────────────  ─────────────────────────────────
    T  쿼리 만들기    transform_query                        서버  (local 이면 exe 에서 한 번 더)
    E  받아 오기      extract_data | aextract_data (필수)     target — server · local(exe) · db
    T  행으로 다듬기  transform_data                         서버

동기 · 비동기 — 받아 오기(E)는 동기 · 비동기 둘 다 쓸 수 있다 (하나만 써도, 둘 다 써도 된다).
    extract_data(query, credentials, **kw)          동기 — urllib(http.make_json_request) · requests · pykrx · DB
    aextract_data(query, credentials, **kw)         비동기 — aiohttp(http.amake_json_request)
  부르는 쪽이 방식을 고른다:
    await Fetcher.fetch_data(params, creds)         비동기 조회 — aextract_data, 없으면 extract_data 를 워커 스레드에서
    Fetcher.fetch_data_sync(params, creds)          동기 조회   — extract_data, 없으면 aextract_data 를 이벤트 루프 하나 띄워서
    QueryExecutor.execute(..., mode="sync")         실행기도 같다 — execute_sync 는 이벤트 루프 없이 부르는 동기 API
  둘 다 쓰면 같은 결과를 내야 한다 — 같은 transform_data 를 거친다.

  - 세 단계(transform_query · extract · transform_data)는 fetcher 마다 직접 쓴다 — 읽는 사람이 한 파일에서 흐름을 본다.
    (베이스에 기본 구현이 있지만 기대지 않는다.)
  - 가공(나누기 · 합치기 · 정렬 · 계산)은 받아 오기에서 끝낸다 — extract 는 model_validate 에 바로 넣을 행(list[dict])을 낸다.
    transform_data 는 검증만 한다:  return [<P><Model>Data.model_validate(d) for d in data]
  - staticmethod · classmethod 둘 다 된다. 공통 도우미가 필요하면 클래스가 아니라 utils/ 의 함수로 둔다.
  - target 은 받아 오기가 어디서 도는지만 정한다. 나머지는 언제나 서버다 — QueryExecutor 가 단계를 나눠 부른다.
  - 비동기 조회에서 동기 extract_data 는 워커 스레드에서 돌려 이벤트 루프를 막지 않는다.
  - cache_ttl 은 이 모델 결과를 캐시해도 되는 시간(초). 실제로 캐시할지는 실행기의 CachePolicy 가 정한다.
  - admin_only 는 관리자만 부를 수 있다는 표시다. 확인은 앱이 경로 입구에서 한다.
"""
import asyncio
from enum import StrEnum
from typing import Any, ClassVar, Generic, Literal, Optional, TypeVar, get_args, get_origin

from MarketPulsePlatform.core.abstract.models import QueryParams
from MarketPulsePlatform.core.common.errors import InvalidParamsError
from MarketPulsePlatform.core.common.sync import run_sync

#: 조회 방식 — async: aextract_data 를 먼저 / sync: extract_data 를 먼저
ExtractMode = Literal["async", "sync"]

Q = TypeVar("Q", bound=QueryParams)
R = TypeVar("R")


class Target(StrEnum):
    """받아 오기(extract) 단계가 도는 곳."""

    SERVER = "server"   # 이 서버 — 외부 API · 계산
    LOCAL = "local"     # 사용자 PC 의 Fetcher(exe) — 서버에서 부르면 막히는 소스
    DB = "db"           # 중앙 DB


class Fetcher(Generic[Q, R]):
    """provider 모델 하나를 조회하는 클래스. 인스턴스를 만들지 않는다 — 단계는 staticmethod (또는 classmethod)."""

    #: 받아 오기 단계가 도는 곳
    target: ClassVar[Target] = Target.SERVER
    #: 결과를 캐시해도 되는 시간(초). None 이면 provider 기본값, 0 이면 캐시하지 않는다
    cache_ttl: ClassVar[Optional[int]] = None
    #: True 면 운영자(관리자)만 부를 수 있는 모델 — 서버 상태처럼. 막는 것은 앱이다 (경로 입구의 guard)
    admin_only: ClassVar[bool] = False
    #: True 면 중간 베이스 (ApiFetcher 등) — 구현 검사를 건너뛴다. 서브클래스에 물려주지 않는다.
    _intermediate_base: ClassVar[bool] = True

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.target = Target(cls.target)  # "local" 처럼 문자열로 적어도 된다. 틀린 값은 여기서 실패
        if cls.__dict__.get("_intermediate_base", False):
            return
        cls._intermediate_base = False
        if not (cls._overrides("extract_data") or cls._overrides("aextract_data")):
            raise TypeError(f"{cls.__name__}: extract_data 또는 aextract_data 를 구현해야 합니다.")
        cls.type_args()  # 타입 인자가 없으면 여기서 바로 실패한다

    # ── 타입 인자 ────────────────────────────────────────────
    @classmethod
    def type_args(cls) -> tuple[type, Any]:
        """(쿼리 모델, 반환 타입) — 클래스 선언의 Fetcher[Q, R] 에서 읽는다."""
        for klass in cls.__mro__:
            for base in klass.__dict__.get("__orig_bases__", ()):
                origin = get_origin(base)
                if isinstance(origin, type) and issubclass(origin, Fetcher):
                    args = get_args(base)
                    if len(args) == 2 and not isinstance(args[0], TypeVar):
                        return args[0], args[1]
        raise TypeError(f"{cls.__name__}: Fetcher[쿼리모델, 반환타입] 으로 선언해야 합니다.")

    @classmethod
    def query_type(cls) -> type[QueryParams]:
        return cls.type_args()[0]

    @classmethod
    def row_type(cls) -> Optional[type]:
        """반환 타입이 list[X] 면 X, 아니면 반환 타입 그 자체."""
        ret = cls.type_args()[1]
        return get_args(ret)[0] if get_origin(ret) is list else ret

    @classmethod
    def _overrides(cls, name: str) -> bool:
        """name 단계를 Fetcher 아래 어느 클래스가 구현했는가 — staticmethod · classmethod 를 가리지 않는다."""
        for klass in cls.__mro__:
            if name in klass.__dict__:
                return klass is not Fetcher
        return False

    # ── 단계 (provider 가 덮어쓴다) ──────────────────────────
    @classmethod
    def transform_query(cls, params: dict[str, Any]) -> Q:
        return cls.query_type().model_validate(params)  # type: ignore[return-value]

    @classmethod
    def extract_data(cls, query: Q, credentials: Optional[dict[str, str]], **kwargs: Any) -> Any:
        raise NotImplementedError

    @classmethod
    async def aextract_data(cls, query: Q, credentials: Optional[dict[str, str]], **kwargs: Any) -> Any:
        raise NotImplementedError

    @classmethod
    def transform_data(cls, query: Q, data: Any, **kwargs: Any) -> R:
        row = cls.row_type()
        if isinstance(data, list):
            return [row.model_validate(d) for d in data]  # type: ignore[return-value, union-attr]
        return row.model_validate(data)  # type: ignore[union-attr]

    # ── 실행 (실행기 · exe 가 부른다. provider 는 덮어쓰지 않는다) ──
    @classmethod
    def make_query(cls, params: dict[str, Any]) -> Q:
        """1단계 — 파라미터 오류는 422."""
        try:
            return cls.transform_query(params)
        except ValueError as exc:   # pydantic ValidationError 포함
            raise InvalidParamsError(f"파라미터 오류: {exc}") from exc

    @classmethod
    def has_sync_extract(cls) -> bool:
        return cls._overrides("extract_data")

    @classmethod
    def has_async_extract(cls) -> bool:
        return cls._overrides("aextract_data")

    @classmethod
    async def run_extract(cls, query: Q, credentials: Optional[dict[str, str]], *, mode: ExtractMode = "async", **kwargs: Any) -> Any:
        """받아 오기 — 이 프로세스에서 (서버면 서버, exe 면 exe). 이벤트 루프 안에서 부른다.

        mode="async": aextract_data, 없으면 extract_data 를 워커 스레드에서
        mode="sync" : extract_data 를 워커 스레드에서, 없으면 aextract_data
        """
        if cls.has_async_extract() and (mode == "async" or not cls.has_sync_extract()):
            return await cls.aextract_data(query, credentials, **kwargs)
        return await asyncio.to_thread(cls.extract_data, query, credentials, **kwargs)

    @classmethod
    def run_extract_sync(cls, query: Q, credentials: Optional[dict[str, str]], **kwargs: Any) -> Any:
        """받아 오기 (동기) — extract_data, 없으면 aextract_data 를 이벤트 루프 하나 띄워서."""
        if cls.has_sync_extract():
            return cls.extract_data(query, credentials, **kwargs)
        return run_sync(lambda: cls.aextract_data(query, credentials, **kwargs))

    @classmethod
    async def finish(cls, query: Q, raw: Any, **kwargs: Any) -> R:
        """행으로 — transform_data (검증만 하므로 이벤트 루프에서 바로)."""
        return cls.transform_data(query, raw, **kwargs)

    @classmethod
    def finish_sync(cls, query: Q, raw: Any, **kwargs: Any) -> R:
        """행으로 (동기)."""
        return cls.transform_data(query, raw, **kwargs)

    @classmethod
    async def fetch_data(cls, params: dict[str, Any], credentials: Optional[dict[str, str]] = None, **kwargs: Any) -> R:
        """비동기 조회 — 모든 단계를 이 프로세스에서. 웹 요청은 QueryExecutor 를 거친다 (target · 캐시)."""
        query = cls.make_query(params)
        raw = await cls.run_extract(query, credentials, **kwargs)
        return await cls.finish(query, raw, **kwargs)

    @classmethod
    def fetch_data_sync(cls, params: dict[str, Any], credentials: Optional[dict[str, str]] = None, **kwargs: Any) -> R:
        """동기 조회 — 이벤트 루프 없이 (배치 · 스크립트 · exe). 모든 단계를 이 프로세스에서."""
        query = cls.make_query(params)
        raw = cls.run_extract_sync(query, credentials, **kwargs)
        return cls.finish_sync(query, raw, **kwargs)
