"""퀀트 대시보드 (/quantlib) — 배치가 적재한 산출물 · 고른 전략 기준의 합성 · 기준월 순위. 로그인 필요.

출처: 배치(MarketpulseBatch build_quant)가 학습 · 검증한 결과(mbs_in_quant_snapshot)와 월별 패널(mbs_in_quant_panel).
서버는 학습하지 않는다 — 적재된 값을 내고, 전략을 고르면 패널로 순위만 세워 합성 줄을 바꾼다.
  QuantDataset   dataset 하나 — factors(팩터 표) · factor_returns(롱숏 곡선) · quantiles · models(모델 검증) · regimes · signals
                 strategy 를 주면 앞의 넷의 합성을 그 전략 점수로 (metadata 에 strategy · weights · note)
  QuantRanking   기준월(as_of 이전 마지막 달, 비우면 이번 달)의 전략 점수 큰 순 — 상위 top_n 에 매수 표시, 지난달이면 실제 수익률
적재 전이면 404 empty_data (metadata.loaded=False). 사용자 전략을 쓰므로 실행기 캐시는 쓰지 않는다.
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, DbFetcher, MetaResult, QueryParams
from MarketPulsePlatform.providers.models.marketpulse.utils.helpers import (
    parse_day, quant_dataset, quant_ranking, require_user,
)


# ── 적재된 산출물 ─────────────────────────────────────────
class MarketpulseQuantDatasetQueryParams(QueryParams):
    """Quant Dataset Query."""

    dataset: str = Field(max_length=30, description="산출물 이름 — 적재된 mbs_in_quant_snapshot.dataset (factors · models …)")
    universe: Optional[str] = Field(default=None, max_length=30, description="유니버스 — 비우면 첫 유니버스 (quant_factor_catalog)")
    strategy: Optional[str] = Field(default=None, max_length=50, description="전략 id — 고르면 합성을 그 전략 점수로")


class MarketpulseQuantDatasetData(Data):
    """산출물 한 행 — dataset 마다 칸이 다르다 (그대로 싣는다)."""


class MarketpulseQuantDatasetFetcher(DbFetcher[MarketpulseQuantDatasetQueryParams, list[MarketpulseQuantDatasetData]]):
    """배치가 적재한 퀀트 산출물 (+ 전략 기준 합성)."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseQuantDatasetQueryParams:
        return MarketpulseQuantDatasetQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseQuantDatasetQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        return quant_dataset(db, require_user(kwargs.get("user_id")), query.universe, query.dataset, query.strategy)

    @staticmethod
    def transform_data(query: MarketpulseQuantDatasetQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult:
        return MetaResult(result=[MarketpulseQuantDatasetData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── 기준월 순위 ───────────────────────────────────────────
class MarketpulseQuantRankingQueryParams(QueryParams):
    """Quant Ranking Query."""

    universe: Optional[str] = Field(default=None, max_length=30, description="유니버스 — 비우면 첫 유니버스 (quant_factor_catalog)")
    strategy: Optional[str] = Field(default=None, max_length=50, description="전략 id — 비우면 첫 기본 제공 전략")
    as_of: Optional[str] = Field(default=None, max_length=10, description="기준일 YYYY-MM-DD — 그날 이전 마지막 달. 비우면 · 잘못된 값이면 이번 달")


class MarketpulseQuantRankingData(Data):
    """종목 하나의 순위 — 점수 · 매수 표시 · (지난달이면) 실제 다음 달 수익률."""

    symbol: str = Field(description="종목 코드")


class MarketpulseQuantRankingFetcher(DbFetcher[MarketpulseQuantRankingQueryParams, list[MarketpulseQuantRankingData]]):
    """기준월의 전략 점수 순위."""

    cache_ttl = 0

    @staticmethod
    def transform_query(params: dict[str, Any]) -> MarketpulseQuantRankingQueryParams:
        return MarketpulseQuantRankingQueryParams(**params)

    @staticmethod
    def extract_data(query: MarketpulseQuantRankingQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        return quant_ranking(db, require_user(kwargs.get("user_id")), query.universe, query.strategy, parse_day(query.as_of))

    @staticmethod
    def transform_data(query: MarketpulseQuantRankingQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult:
        return MetaResult(result=[MarketpulseQuantRankingData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
