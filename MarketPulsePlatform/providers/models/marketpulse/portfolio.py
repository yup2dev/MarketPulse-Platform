"""내 포트폴리오 — 거래 기록으로 계산한 요약 · 보유 · 비중 · 성과 · 거래 목록. 로그인 필요.

출처: 앱의 portfolios · transactions + 배치가 적재한 일별 종가(mbs_in_stk_stbd) · 환율(mbs_in_fx_stbd) · 종목 마스터.
받아 오기: utils/portfolio 가 계산 (이동평균 단가 · 마지막 적재일 종가로 평가 · 합계는 포트폴리오 통화).
  PortfolioSummary        평가액 · 원금 · 평가/실현 손익 · 하루 변동 한 줄
  PortfolioHoldings       종목별 수량 · 단가 · 평가액 · 손익률 · 비중
  PortfolioAllocation     종목 · 섹터 · 통화별 비중
  PortfolioPerformance    거래일마다 가치 · 원금 · 시간가중수익률 · 벤치마크 · 낙폭 (extra.metadata = 벤치마크 · 위험 지표)
  PortfolioTransactions   거래 목록 (최근 순)
쓰기(포트폴리오 · 거래 넣기 · 고치기 · 지우기)는 /api/user-portfolio 다.
사용자마다 다른 값이라 실행기 캐시는 쓰지 않는다 (cache_ttl=0).
"""
from datetime import date as date_type
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, DbFetcher, MetaResult, QueryParams
from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import require_user
from MarketPulsePlatform.providers.models.marketpulse.utils.portfolio import (
    portfolio_allocation, portfolio_holdings, portfolio_performance, portfolio_summary, portfolio_transactions,
)


# ── 요약 ────────────────────────────────────────────────
class MarketpulsePortfolioSummaryQueryParams(QueryParams):
    """PortfolioSummary Query."""

    portfolio: Optional[str] = Field(default=None, max_length=50, description="포트폴리오 id — 비우면 기본(없으면 첫) 포트폴리오")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (거래를 고친 시각) — 계산에 쓰지 않는다")


class MarketpulsePortfolioSummaryData(Data):
    """포트폴리오 요약 — 금액은 포트폴리오 통화."""

    portfolio_id: str = Field(description="포트폴리오 id")
    name: str = Field(description="이름")
    currency: str = Field(description="기준 통화 (KRW · USD)")
    holdings: int = Field(description="보유 종목 수")
    total_value: float = Field(description="평가액")
    total_cost: float = Field(description="투자 원금")
    unrealized_pnl: float = Field(description="평가 손익")
    unrealized_pnl_pct: Optional[float] = Field(default=None, description="평가 손익률 (%)")
    realized_pnl: float = Field(description="실현 손익 (배당 포함)")
    day_change: float = Field(description="하루 변동")
    day_change_pct: Optional[float] = Field(default=None, description="하루 변동률 (%)")
    price_date: Optional[str] = Field(default=None, description="평가에 쓴 마지막 종가일")
    missing_fx: list[str] = Field(description="환율이 없어 합계에서 빠진 통화")


class MarketpulsePortfolioSummaryFetcher(DbFetcher[MarketpulsePortfolioSummaryQueryParams, list[MarketpulsePortfolioSummaryData]]):
    """포트폴리오 하나의 평가액 · 손익."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulsePortfolioSummaryQueryParams:
        return MarketpulsePortfolioSummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulsePortfolioSummaryQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return portfolio_summary(db, require_user(kwargs.get("user_id")), query.portfolio)

    @staticmethod
    def transform_data(query: MarketpulsePortfolioSummaryQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulsePortfolioSummaryData]:
        return [MarketpulsePortfolioSummaryData.model_validate(d) for d in data]


# ── 보유 종목 ──────────────────────────────────────────
class MarketpulsePortfolioHoldingsQueryParams(QueryParams):
    """PortfolioHoldings Query."""

    portfolio: Optional[str] = Field(default=None, max_length=50, description="포트폴리오 id — 비우면 기본(없으면 첫) 포트폴리오")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (거래를 고친 시각) — 계산에 쓰지 않는다")


class MarketpulsePortfolioHoldingsData(Data):
    """보유 종목 하나 — 가격 · 원가는 종목 통화, base_value 는 포트폴리오 통화."""

    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목 이름")
    sector: Optional[str] = Field(default=None, description="섹터")
    currency: Optional[str] = Field(default=None, description="종목 통화")
    quantity: float = Field(description="수량")
    avg_cost: float = Field(description="평균 단가")
    total_cost: float = Field(description="원가")
    current_price: Optional[float] = Field(default=None, description="마지막 종가")
    price_date: Optional[str] = Field(default=None, description="종가일")
    change_pct: Optional[float] = Field(default=None, description="등락률 (%)")
    market_value: Optional[float] = Field(default=None, description="평가액 (종목 통화)")
    base_value: Optional[float] = Field(default=None, description="평가액 (포트폴리오 통화) — 종가가 없으면 원가, 환율이 없으면 빈 값")
    base_currency: str = Field(description="포트폴리오 통화")
    fx_rate: Optional[float] = Field(default=None, description="종목 통화 → 포트폴리오 통화 환율")
    unrealized_pnl: Optional[float] = Field(default=None, description="평가 손익 (종목 통화)")
    unrealized_pnl_pct: Optional[float] = Field(default=None, description="평가 손익률 (%)")
    realized_pnl: float = Field(description="실현 손익 (종목 통화)")
    weight: Optional[float] = Field(default=None, description="비중 (%)")


class MarketpulsePortfolioHoldingsFetcher(DbFetcher[MarketpulsePortfolioHoldingsQueryParams, list[MarketpulsePortfolioHoldingsData]]):
    """보유 종목 — 비중 큰 순."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulsePortfolioHoldingsQueryParams:
        return MarketpulsePortfolioHoldingsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulsePortfolioHoldingsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return portfolio_holdings(db, require_user(kwargs.get("user_id")), query.portfolio)

    @staticmethod
    def transform_data(query: MarketpulsePortfolioHoldingsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulsePortfolioHoldingsData]:
        return [MarketpulsePortfolioHoldingsData.model_validate(d) for d in data]


# ── 비중 ────────────────────────────────────────────────
class MarketpulsePortfolioAllocationQueryParams(QueryParams):
    """PortfolioAllocation Query."""

    portfolio: Optional[str] = Field(default=None, max_length=50, description="포트폴리오 id — 비우면 기본(없으면 첫) 포트폴리오")
    by: Literal["sector", "holding", "currency"] = Field(default="sector", description="나누는 기준 — 섹터 · 종목 · 통화")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (거래를 고친 시각) — 계산에 쓰지 않는다")


class MarketpulsePortfolioAllocationData(Data):
    """비중 한 조각."""

    label: str = Field(description="섹터 · 종목 · 통화 이름")
    weight: float = Field(description="비중 (%)")


class MarketpulsePortfolioAllocationFetcher(DbFetcher[MarketpulsePortfolioAllocationQueryParams, list[MarketpulsePortfolioAllocationData]]):
    """평가액 비중 — 큰 순."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulsePortfolioAllocationQueryParams:
        return MarketpulsePortfolioAllocationQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulsePortfolioAllocationQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return portfolio_allocation(db, require_user(kwargs.get("user_id")), query.portfolio, query.by)

    @staticmethod
    def transform_data(query: MarketpulsePortfolioAllocationQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulsePortfolioAllocationData]:
        return [MarketpulsePortfolioAllocationData.model_validate(d) for d in data]


# ── 성과 ────────────────────────────────────────────────
class MarketpulsePortfolioPerformanceQueryParams(QueryParams):
    """PortfolioPerformance Query."""

    portfolio: Optional[str] = Field(default=None, max_length=50, description="포트폴리오 id — 비우면 기본(없으면 첫) 포트폴리오")
    period: Literal["1M", "3M", "6M", "1Y", "3Y", "YTD", "ALL"] = Field(default="3M", description="기간 (ALL = 첫 거래일부터)")
    benchmark: Optional[str] = Field(default=None, max_length=20, description="벤치마크 종목 코드 — 비우면 통화별 기본(KRW 069500 · 그 밖 SPY), 'none' 이면 비교 안 함")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (거래를 고친 시각) — 계산에 쓰지 않는다")


class MarketpulsePortfolioPerformanceData(Data):
    """거래일 하나 — 금액은 포트폴리오 통화."""

    date: date_type = Field(description="거래일")
    value: float = Field(description="평가액")
    cost: float = Field(description="투자 원금")
    pnl: float = Field(description="평가 손익")
    pnl_pct: Optional[float] = Field(default=None, description="평가 손익률 (%)")
    twr_pct: float = Field(description="시간가중수익률 누적 (%) — 사고판 돈을 뺀 가격 변화")
    drawdown_pct: Optional[float] = Field(default=None, description="고점 대비 낙폭 (%)")
    bench_pct: Optional[float] = Field(default=None, description="벤치마크 누적 (%)")


class MarketpulsePortfolioPerformanceFetcher(DbFetcher[MarketpulsePortfolioPerformanceQueryParams, list[MarketpulsePortfolioPerformanceData]]):
    """기간 안 거래일마다의 가치 · 수익률."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulsePortfolioPerformanceQueryParams:
        return MarketpulsePortfolioPerformanceQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulsePortfolioPerformanceQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        return portfolio_performance(db, require_user(kwargs.get("user_id")), query.portfolio, query.period, query.benchmark)

    @staticmethod
    def transform_data(query: MarketpulsePortfolioPerformanceQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult:
        return MetaResult(result=[MarketpulsePortfolioPerformanceData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── 거래 ────────────────────────────────────────────────
class MarketpulsePortfolioTransactionsQueryParams(QueryParams):
    """PortfolioTransactions Query."""

    portfolio: Optional[str] = Field(default=None, max_length=50, description="포트폴리오 id — 비우면 기본(없으면 첫) 포트폴리오")
    rev: Optional[str] = Field(default=None, max_length=20, description="화면이 다시 부르게 붙이는 표시 (거래를 고친 시각) — 계산에 쓰지 않는다")


class MarketpulsePortfolioTransactionsData(Data):
    """거래 하나 — _type · _tone(꼬리표)은 화면 표시용이라 그대로 싣는다."""

    transaction_id: str = Field(description="거래 id")
    portfolio_id: str = Field(description="포트폴리오 id")
    symbol: str = Field(description="종목 코드")
    name: str = Field(description="종목 이름")
    currency: Optional[str] = Field(default=None, description="종목 통화")
    transaction_type: str = Field(description="BUY · SELL · DIVIDEND")
    transaction_date: date_type = Field(description="거래일")
    quantity: float = Field(description="수량")
    price: float = Field(description="가격 (배당은 주당 금액)")
    commission: float = Field(description="수수료")
    tax: float = Field(description="세금")
    total_amount: float = Field(description="비용까지 더한 금액")
    notes: Optional[str] = Field(default=None, description="메모")


class MarketpulsePortfolioTransactionsFetcher(DbFetcher[MarketpulsePortfolioTransactionsQueryParams, list[MarketpulsePortfolioTransactionsData]]):
    """거래 목록 — 최근 순."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulsePortfolioTransactionsQueryParams:
        return MarketpulsePortfolioTransactionsQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulsePortfolioTransactionsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return portfolio_transactions(db, require_user(kwargs.get("user_id")), query.portfolio)

    @staticmethod
    def transform_data(query: MarketpulsePortfolioTransactionsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[MarketpulsePortfolioTransactionsData]:
        return [MarketpulsePortfolioTransactionsData.model_validate(d) for d in data]
