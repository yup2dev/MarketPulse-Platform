"""표준 모델 FundPerformance — 13F 보유 종목으로 추정한 분기별 수익률 (1행 = 1분기).

실제 NAV 수익률이 아니다 — coverage_pct · derivative_weight_pct 가 신뢰도 지표다.
"""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class FundPerformanceQueryParams(QueryParams):
    """기관 추정 수익률"""

    institution_key: str = Field(description="기관 식별자 (예: berkshire) 또는 CIK")
    quarters: int = Field(default=8, ge=2, description="최근 몇 분기 (수익률은 분기쌍 비교라 행 수는 이보다 1 적다)")


class FundPerformanceData(Data):
    institution_key: Optional[str] = Field(default=None, description="기관 식별자")
    name: Optional[str] = Field(default=None, description="기관명")
    manager: Optional[str] = Field(default=None, description="운용역")
    period: Optional[str] = Field(default=None, description="분기말 기준일 (YYYY-MM-DD)")
    filing_date: Optional[str] = Field(default=None, description="13F 제출일 (YYYY-MM-DD)")
    return_pct: Optional[float] = Field(default=None, description="분기 추정 수익률 (%) — 직전 분기말 대비")
    cumulative_return_pct: Optional[float] = Field(default=None, description="적재 구간 누적 추정 수익률 (%)")
    aum_change_pct: Optional[float] = Field(default=None, description="13F 신고 총액 변화율 (%) — 자금 유출입 · 매매 포함")
    total_value: Optional[float] = Field(default=None, description="분기말 13F 신고 총액 ($)")
    num_holdings: Optional[int] = Field(default=None, description="보유 종목 수 (보통주)")
    coverage_pct: Optional[float] = Field(default=None, description="추정이 커버한 직전 분기 비중 (%) — 낮을수록 신뢰도 낮음")
    derivative_weight_pct: Optional[float] = Field(default=None, description="파생(Put/Call) 명목가치 비중 (%) — 산출에서 제외")
    matched_positions: Optional[int] = Field(default=None, description="두 분기에 모두 있어 수익률을 낸 종목 수")
    excluded_positions: Optional[int] = Field(default=None, description="분할 등으로 가격이 튀어 제외한 종목 수")
    top_contributor: Optional[str] = Field(default=None, description="기여도 최대 종목")
    top_contributor_pct: Optional[float] = Field(default=None, description="그 종목의 기여도 (%p)")
    top_detractor: Optional[str] = Field(default=None, description="기여도 최소 종목")
    top_detractor_pct: Optional[float] = Field(default=None, description="그 종목의 기여도 (%p)")
