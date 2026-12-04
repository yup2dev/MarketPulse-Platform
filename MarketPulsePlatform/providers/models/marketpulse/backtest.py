"""백테스트 — 적재된 월별 패널(mbs_in_quant_panel)로 전략 · 포트폴리오를 서버가 시뮬레이션한다. 로그인 필요.

출처: 배치(MarketpulseBatch build_quant)가 적재한 패널 + 사용자 전략(user_quant_strategies) · 묶음(user_quant_portfolios).
받아 오기: utils/backtesting 엔진이 계산 (결과 캐시는 엔진 안 — 같은 조건 · 같은 패널 버전이면 다시 계산하지 않는다).
  BacktestResult   전략 하나의 실행 결과 { name, config, metrics, equity, trades, holdings, … } + 파생 계열
                   (equity_view · monthly · rolling) — 백테스트 결과 위젯(bt-run-*)이 그린다
  BacktestCompare  같은 조건으로 전략마다 실행한 손익 { strategy_id, name, metrics, equity(누적 %) } — 전략별 손익 위젯
패널 상태는 extra.metadata.panel. 패널이 아직 없으면 404 empty_data (metadata 에 패널 상태).
사용자마다 다른 값이라 실행기 캐시는 쓰지 않는다 (cache_ttl=0).
"""
from datetime import date
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, DbFetcher, MetaResult, QueryParams
from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import (
    MAX_COST_BPS, require_user, run_compare, run_result,
)


# ── 실행 결과 ─────────────────────────────────────────────
class MarketpulseBacktestResultQueryParams(QueryParams):
    """Backtest Result Query."""

    strategy: Optional[str] = Field(default=None, max_length=60, description="전략 id — 비우면 첫 기본 제공 전략. 'pf:<id>' 면 내 퀀트 포트폴리오")
    start: Optional[date] = Field(default=None, description="시작일")
    end: Optional[date] = Field(default=None, description="종료일")
    benchmark: Optional[str] = Field(default=None, max_length=20, description="벤치마크 코드 (quant_factor_catalog 의 benchmark) — 비우면 첫 벤치마크")
    cost: Optional[float] = Field(default=None, ge=0, le=MAX_COST_BPS, description="편도 거래비용 (bp) — 비우면 10 (포트폴리오는 그 비용)")
    months: int = Field(default=0, ge=0, description="equity_view 기간 (최근 N개월, 0 = 전부)")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (전략을 고친 시각) — 계산에 쓰지 않는다")


class MarketpulseBacktestResultData(Data):
    """전략 하나의 실행 결과 — 계열 · 표(equity · trades · holdings · monthly · rolling …)는 그대로 싣는다 (extra)."""

    strategy_id: str = Field(description="전략 id ('pf:<id>' = 포트폴리오)")
    name: str = Field(description="전략 이름")
    config: dict[str, Any] = Field(description="실행 조건 — 다시 돌릴 수 있게 (점수 · 보유 수 · 리밸런싱 · 벤치마크 · 비용 · 조건)")
    metrics: dict[str, Any] = Field(description="성과 지표 — 총수익 · CAGR · 변동성 · 샤프 · 소르티노 · 최대 낙폭 · 승률 · benchmark")
    note: Optional[str] = Field(default=None, description="계산 가정 · 한계")


class MarketpulseBacktestResultFetcher(DbFetcher[MarketpulseBacktestResultQueryParams, list[MarketpulseBacktestResultData]]):
    """전략 · 포트폴리오 백테스트 실행 결과."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseBacktestResultQueryParams:
        return MarketpulseBacktestResultQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseBacktestResultQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        return run_result(db, require_user(kwargs.get("user_id")), query.strategy, query.start, query.end,
                          query.benchmark, query.cost, query.months)

    @staticmethod
    def transform_data(query: MarketpulseBacktestResultQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult:
        return MetaResult(result=[MarketpulseBacktestResultData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── 전략별 손익 비교 ──────────────────────────────────────
class MarketpulseBacktestCompareQueryParams(QueryParams):
    """Backtest Compare Query — 전략은 고르지 않는다 (위젯이 고른 것만 그린다)."""

    start: Optional[date] = Field(default=None, description="시작일")
    end: Optional[date] = Field(default=None, description="종료일")
    benchmark: Optional[str] = Field(default=None, max_length=20, description="벤치마크 코드 (quant_factor_catalog 의 benchmark) — 비우면 첫 벤치마크")
    cost: float = Field(default=10.0, ge=0, le=MAX_COST_BPS, description="편도 거래비용 (bp)")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 — 계산에 쓰지 않는다")


class MarketpulseBacktestCompareData(Data):
    """전략 하나의 손익 — equity 점마다 누적 수익률(strategy_pct · benchmark_pct)."""

    strategy_id: str = Field(description="전략 id")
    name: str = Field(description="전략 이름")
    builtin: bool = Field(description="기본 제공 전략인가")
    score_kind: str = Field(description="점수 종류 (factor · ml · none)")
    metrics: dict[str, Any] = Field(description="성과 지표")
    equity: list[dict[str, Any]] = Field(description="월말 자산 · 누적 수익률")


class MarketpulseBacktestCompareFetcher(DbFetcher[MarketpulseBacktestCompareQueryParams, list[MarketpulseBacktestCompareData]]):
    """같은 조건으로 전략마다(기본 제공 + 내 전략, 최대 20개) 실행한 손익."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseBacktestCompareQueryParams:
        return MarketpulseBacktestCompareQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseBacktestCompareQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        return run_compare(db, require_user(kwargs.get("user_id")), query.start, query.end, query.benchmark, query.cost)

    @staticmethod
    def transform_data(query: MarketpulseBacktestCompareQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult:
        return MetaResult(result=[MarketpulseBacktestCompareData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
