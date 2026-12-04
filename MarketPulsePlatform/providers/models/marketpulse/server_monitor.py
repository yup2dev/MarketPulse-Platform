"""서버 상태 — 이 서버 프로세스가 모은 부하 · 메모리 · 요청 성능 (운영 모니터링 화면 /admin). 관리자 전용.

출처: core.common.monitor — 요청 계측 미들웨어(app/middleware.py)와 15초 표본(/proc · cgroup)이 프로세스 메모리에 쌓는다.
받아 오기: 그 값을 화면이 그릴 행으로 읽기만 한다 (외부 호출 · 키 없음). 재시작하면 처음부터 다시 쌓인다.
캐시하지 않는다 (cache_ttl=0) — 몇 초마다 새로 읽는 값이다.

행의 _state · _tone 칸(표의 꼬리표 글자 · 색)은 화면 표시용이라 Data 에 선언하지 않고 그대로 싣는다 (extra).
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ComputeFetcher, Data, QueryParams
from MarketPulsePlatform.core.common import monitor


# ── 요약 줄 ───────────────────────────────────────────────
class MarketpulseServerSummaryQueryParams(QueryParams):
    """Server Summary Query — 파라미터 없음."""


class MarketpulseServerSummaryData(Data):
    """서버 상태 요약 한 칸 (kpis 뷰)."""

    id: str = Field(description="칸 id (who · load · cpu · mem · swap · cg · rss · rpm · p95 · inflight)")
    label: str = Field(description="이름")
    value: str = Field(description="값 (표시용 글자)")
    sub: Optional[str] = Field(default=None, description="보조 설명")
    tone: Optional[int] = Field(default=None, description="음수면 경고 색")
    lead: Optional[bool] = Field(default=None, description="맨 앞 칸 (서버 이름 · 가동 시간)")


class MarketpulseServerSummaryFetcher(ComputeFetcher[MarketpulseServerSummaryQueryParams, list[MarketpulseServerSummaryData]]):
    """가동 시간 · 부하 · CPU · 메모리 · 스왑 · 컨테이너 메모리 · 요청 수 · p95 · 처리 중을 한 줄로."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseServerSummaryQueryParams:
        return MarketpulseServerSummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseServerSummaryQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return monitor.summary()

    @staticmethod
    def transform_data(query: MarketpulseServerSummaryQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseServerSummaryData]:
        return [MarketpulseServerSummaryData.model_validate(d) for d in data]


# ── 시스템 표본 (15초) ────────────────────────────────────
class MarketpulseServerSystemQueryParams(QueryParams):
    """Server System Query — 파라미터 없음."""


class MarketpulseServerSystemData(Data):
    """15초마다 뜬 시스템 표본 하나 (lines 뷰 — x = time). Linux 가 아니면 대부분 비어 있다."""

    time: str = Field(description="시각 (KST HH:MM:SS)")
    cpu_pct: Optional[float] = Field(default=None, description="호스트 CPU %")
    iowait_pct: Optional[float] = Field(default=None, description="iowait %")
    app_cpu_pct: Optional[float] = Field(default=None, description="이 프로세스 CPU %")
    mem_pct: Optional[float] = Field(default=None, description="메모리 사용 %")
    swap_pct: Optional[float] = Field(default=None, description="스왑 사용 %")
    cg_pct: Optional[float] = Field(default=None, description="컨테이너 메모리 %")
    mem_mb: Optional[float] = Field(default=None, description="메모리 사용 MB")
    swap_mb: Optional[float] = Field(default=None, description="스왑 사용 MB")
    cg_mb: Optional[float] = Field(default=None, description="컨테이너 메모리 MB")
    rss_mb: Optional[float] = Field(default=None, description="이 프로세스 RSS MB")
    load1: Optional[float] = Field(default=None, description="1분 부하")
    load5: Optional[float] = Field(default=None, description="5분 부하")
    swap_in_kbs: Optional[float] = Field(default=None, description="스왑 입력 KB/s")
    swap_out_kbs: Optional[float] = Field(default=None, description="스왑 출력 KB/s")
    inflight: Optional[int] = Field(default=None, description="처리 중인 요청 수")
    threads: Optional[int] = Field(default=None, description="동기 경로 스레드 풀 사용 수")


class MarketpulseServerSystemFetcher(ComputeFetcher[MarketpulseServerSystemQueryParams, list[MarketpulseServerSystemData]]):
    """최근 2시간의 15초 표본 — CPU · 메모리 · 스왑 · 부하 · 처리 중."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseServerSystemQueryParams:
        return MarketpulseServerSystemQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseServerSystemQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return monitor.system_series()

    @staticmethod
    def transform_data(query: MarketpulseServerSystemQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseServerSystemData]:
        return [MarketpulseServerSystemData.model_validate(d) for d in data]


# ── 분 단위 요청 ──────────────────────────────────────────
class MarketpulseServerTrafficQueryParams(QueryParams):
    """Server Traffic Query — 파라미터 없음."""


class MarketpulseServerTrafficData(Data):
    """1분 묶음 하나 (lines 뷰). 요청이 없던 분도 0 으로 채운다."""

    time: str = Field(description="분 (KST HH:MM)")
    count: int = Field(description="요청 수")
    errors: int = Field(description="5xx 수")
    avg_ms: Optional[float] = Field(default=None, description="평균 응답 ms")
    p95_ms: Optional[float] = Field(default=None, description="p95 응답 ms")


class MarketpulseServerTrafficFetcher(ComputeFetcher[MarketpulseServerTrafficQueryParams, list[MarketpulseServerTrafficData]]):
    """최근 2시간의 분당 요청 · 오류 · 평균 · p95."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseServerTrafficQueryParams:
        return MarketpulseServerTrafficQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseServerTrafficQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return monitor.traffic_series()

    @staticmethod
    def transform_data(query: MarketpulseServerTrafficQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseServerTrafficData]:
        return [MarketpulseServerTrafficData.model_validate(d) for d in data]


# ── 경로별 누계 ───────────────────────────────────────────
class MarketpulseServerEndpointsQueryParams(QueryParams):
    """Server Endpoints Query — 파라미터 없음."""


class MarketpulseServerEndpointsData(Data):
    """경로 하나의 누계 (table 뷰) — 쓴 시간 합이 큰 순."""

    route: str = Field(description="'METHOD 경로 템플릿'")
    count: int = Field(description="횟수")
    errors: int = Field(description="5xx 수")
    avg_ms: Optional[float] = Field(default=None, description="평균 ms")
    p95_ms: Optional[float] = Field(default=None, description="p95 ms")
    max_ms: Optional[float] = Field(default=None, description="최대 ms")
    total_s: Optional[float] = Field(default=None, description="쓴 시간 합 (초)")
    last: Optional[str] = Field(default=None, description="마지막 호출 (HH:MM)")


class MarketpulseServerEndpointsFetcher(ComputeFetcher[MarketpulseServerEndpointsQueryParams, list[MarketpulseServerEndpointsData]]):
    """앱 시작 후 경로별 횟수 · 평균 · p95 · 최대 · 합 · 오류."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseServerEndpointsQueryParams:
        return MarketpulseServerEndpointsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseServerEndpointsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return monitor.endpoints()

    @staticmethod
    def transform_data(query: MarketpulseServerEndpointsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseServerEndpointsData]:
        return [MarketpulseServerEndpointsData.model_validate(d) for d in data]


# ── 요청 목록 (처리 중 · 느린 요청) ─────────────────────────
class MarketpulseServerRequestsQueryParams(QueryParams):
    """Server Requests Query."""

    __json_schema_extra__ = {"kind": {"choices": ["inflight", "slow"]}}

    kind: Literal["inflight", "slow"] = Field(default="inflight", description="inflight = 지금 처리 중 (오래된 것부터) · slow = 최근 1초 이상 · 5xx (최신부터)")


class MarketpulseServerRequestsData(Data):
    """요청 하나 (table 뷰)."""

    time: str = Field(description="시작 · 끝 시각 (KST HH:MM:SS)")
    method: str = Field(description="HTTP 메서드")
    path: str = Field(description="경로")
    elapsed_ms: int = Field(description="걸린 ms (처리 중이면 지금까지)")


class MarketpulseServerRequestsFetcher(ComputeFetcher[MarketpulseServerRequestsQueryParams, list[MarketpulseServerRequestsData]]):
    """지금 처리 중인 요청 · 최근 느린 요청과 5xx — 멈춘 요청 찾기."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseServerRequestsQueryParams:
        return MarketpulseServerRequestsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseServerRequestsQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return monitor.slow_requests() if query.kind == "slow" else monitor.inflight()

    @staticmethod
    def transform_data(query: MarketpulseServerRequestsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseServerRequestsData]:
        return [MarketpulseServerRequestsData.model_validate(d) for d in data]
