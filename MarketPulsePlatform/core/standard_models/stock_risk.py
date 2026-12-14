"""표준 모델 StockRisk — 종목별 위험 · 성과 지표 (기간 하나 · 벤치마크 하나 대비). 1행 = 종목 하나.

계산은 core.common.risk (일간 수익률 · 연 환산 252일). 수익률 · 변동성 · 낙폭 · 알파는 % 단위.
벤치마크 선택지는 provider 마다 다르다 (kis: kospi · kosdaq · kospi200) — provider QueryParams 에.
"""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class StockRiskQueryParams(QueryParams):
    """종목 위험 지표"""

    symbol: str = Field(description="종목 코드 (쉼표로 여러 개)")
    start_date: Optional[date_type] = Field(default=None, description="시작일 (비우면 1년 전)")
    end_date: Optional[date_type] = Field(default=None, description="종료일 (비우면 오늘)")
    risk_free: float = Field(default=0.0, ge=0, le=50, description="무위험 수익률 (연 %, 샤프 · 알파에 쓴다)")


class StockRiskData(Data):
    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    benchmark: Optional[str] = Field(default=None, description="벤치마크")
    start_date: Optional[date_type] = Field(default=None, description="첫 거래일")
    end_date: Optional[date_type] = Field(default=None, description="마지막 거래일")
    observations: Optional[int] = Field(default=None, description="일간 수익률 개수")
    last_close: Optional[float] = Field(default=None, description="마지막 종가")
    period_return: Optional[float] = Field(default=None, description="기간 수익률 (%)")
    annual_return: Optional[float] = Field(default=None, description="연 환산 수익률 (%, 일평균 × 252)")
    annual_volatility: Optional[float] = Field(default=None, description="연 환산 변동성 (%, 일 표준편차 × √252)")
    sharpe: Optional[float] = Field(default=None, description="샤프 지수 ((연수익률 - 무위험) / 연변동성)")
    beta: Optional[float] = Field(default=None, description="베타 (벤치마크 대비 민감도)")
    correlation: Optional[float] = Field(default=None, description="벤치마크와의 상관계수")
    alpha: Optional[float] = Field(default=None, description="젠센 알파 (연 %, 무위험 수익률 반영)")
    max_drawdown: Optional[float] = Field(default=None, description="최대 낙폭 (%)")
    benchmark_return: Optional[float] = Field(default=None, description="벤치마크 기간 수익률 (%)")
