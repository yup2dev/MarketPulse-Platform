"""배치 모니터링 — 로컬 배치가 운영 DB 에 올린 작업 목록 · 실행 기록 (운영 모니터링 화면 /admin?tab=batch). 관리자 전용.

출처: 배치는 운영 서버가 아니라 로컬에서 돈다. 적재 결과를 운영 DB 에 반영할 때 작업 정의(mbs_batch_job)와
실행 기록(mbs_batch_run)도 같이 올린다 — 반영(sync) 자체도 job='sync' 한 행으로 남는다.
받아 오기: 그 두 테이블과, 작업이 적재하는 테이블의 최신 기준일(base_ymd) · 행 수를 읽기만 한다. 캐시하지 않는다.
  테이블 최신 기준일 · 행 수는 반영(sync) 끝에 서버가 세어 둔 mbs_batch_table 을 읽는다 (없으면 직접 센다).
  BatchSummary   한 줄 요약 — 마지막 실행 · 마지막 운영 반영 · 24시간 실패 · 작업 상태
  BatchJobs      작업마다 마지막 실행 · 상태 · 데이터 기준일 · 테이블별 최신 기준일과 행 수
  BatchRuns      최근 실행 기록 (작업 · 상태로 거르기)
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, DbFetcher, QueryParams
from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import batch_jobs, batch_runs, batch_summary


# ── 요약 줄 ───────────────────────────────────────────────
class MarketpulseBatchSummaryQueryParams(QueryParams):
    """Batch Summary Query — 파라미터 없음."""


class MarketpulseBatchSummaryData(Data):
    """배치 요약 한 칸 (kpis 뷰)."""

    id: str = Field(description="칸 id (last · sync · failed · jobs)")
    label: str = Field(description="이름")
    value: str = Field(description="값 (표시용 글자)")
    sub: Optional[str] = Field(default=None, description="보조 설명")
    tone: Optional[str] = Field(default=None, description="값의 색 — error 면 오류 빨강")
    lead: Optional[bool] = Field(default=None, description="맨 앞 칸")


class MarketpulseBatchSummaryFetcher(DbFetcher[MarketpulseBatchSummaryQueryParams, list[MarketpulseBatchSummaryData]]):
    """마지막 실행 · 운영 반영 · 24시간 실패 · 작업 상태를 한 줄로."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseBatchSummaryQueryParams:
        return MarketpulseBatchSummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseBatchSummaryQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return batch_summary(db)

    @staticmethod
    def transform_data(query: MarketpulseBatchSummaryQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseBatchSummaryData]:
        return [MarketpulseBatchSummaryData.model_validate(d) for d in data]


# ── 작업별 상태 ───────────────────────────────────────────
class MarketpulseBatchJobsQueryParams(QueryParams):
    """Batch Jobs Query — 파라미터 없음."""


class MarketpulseBatchJobsData(Data):
    """작업 하나 — 마지막 실행과 적재 테이블 상태. _state · _tone(꼬리표)은 화면 표시용이라 그대로 싣는다."""

    job: str = Field(description="작업 id")
    name: str = Field(description="작업 이름")
    description: Optional[str] = Field(default=None, description="설명")
    schedule: Optional[str] = Field(default=None, description="주기 (사람이 읽는 글자)")
    status: Optional[str] = Field(default=None, description="마지막 실행 상태 (success · failed · running · skipped)")
    started: Optional[str] = Field(default=None, description="마지막 실행 시각 (KST MM-DD HH:MM)")
    ago: Optional[str] = Field(default=None, description="마지막 실행이 얼마 전인지")
    last_success: Optional[str] = Field(default=None, description="마지막 성공 시각 (KST)")
    duration_s: Optional[float] = Field(default=None, description="걸린 시간 (초)")
    rows: Optional[int] = Field(default=None, description="적재 행 수")
    data_as_of: Optional[str] = Field(default=None, description="적재 테이블의 최신 기준일 (base_ymd 가 있는 테이블 중 가장 늦은 날)")
    tables: Optional[str] = Field(default=None, description="테이블별 최신 기준일 (행 수)")
    message: Optional[str] = Field(default=None, description="마지막 실행 메시지 (실패면 오류)")


class MarketpulseBatchJobsFetcher(DbFetcher[MarketpulseBatchJobsQueryParams, list[MarketpulseBatchJobsData]]):
    """작업 목록 (mbs_batch_job) 순서대로 마지막 실행 · 상태 · 데이터 기준일."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseBatchJobsQueryParams:
        return MarketpulseBatchJobsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseBatchJobsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return batch_jobs(db)

    @staticmethod
    def transform_data(query: MarketpulseBatchJobsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseBatchJobsData]:
        return [MarketpulseBatchJobsData.model_validate(d) for d in data]


# ── 실행 기록 ─────────────────────────────────────────────
class MarketpulseBatchRunsQueryParams(QueryParams):
    """Batch Runs Query."""

    job: Optional[str] = Field(default=None, max_length=50, description="작업 id — 비우면 전부")
    status: Optional[Literal["success", "failed", "running", "skipped"]] = Field(default=None, description="상태 — 비우면 전부")
    limit: int = Field(default=100, ge=1, le=500, description="최근 몇 건")


class MarketpulseBatchRunsData(Data):
    """실행 한 번."""

    run_id: str = Field(description="실행 id (<작업>-<UTC 시각>)")
    job: str = Field(description="작업 id (운영 반영은 sync)")
    status: str = Field(description="상태 (success · failed · running · skipped)")
    started: Optional[str] = Field(default=None, description="시작 시각 (KST MM-DD HH:MM)")
    ago: Optional[str] = Field(default=None, description="얼마 전인지")
    duration_s: Optional[float] = Field(default=None, description="걸린 시간 (초)")
    rows: Optional[int] = Field(default=None, description="적재 행 수")
    tables: Optional[str] = Field(default=None, description="테이블별 적재 행 수")
    message: Optional[str] = Field(default=None, description="메시지 (실패면 오류)")
    host: Optional[str] = Field(default=None, description="실행한 컴퓨터")
    synced: Optional[str] = Field(default=None, description="운영 DB 에 반영된 시각 (KST)")


class MarketpulseBatchRunsFetcher(DbFetcher[MarketpulseBatchRunsQueryParams, list[MarketpulseBatchRunsData]]):
    """최근 실행 기록 (새것부터)."""

    admin_only = True
    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseBatchRunsQueryParams:
        return MarketpulseBatchRunsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseBatchRunsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return batch_runs(db, query.job, query.status, query.limit)

    @staticmethod
    def transform_data(query: MarketpulseBatchRunsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulseBatchRunsData]:
        return [MarketpulseBatchRunsData.model_validate(d) for d in data]
