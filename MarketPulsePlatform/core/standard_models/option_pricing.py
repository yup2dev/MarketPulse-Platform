"""표준 모델 OptionPricing — 옵션 이론가 · 그릭스 계산."""
from datetime import date as date_type
from typing import Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams

OptionType = Literal["call", "put"]
ExerciseStyle = Literal["european", "american"]
PricingEngine = Literal["analytic", "binomial", "mc"]


class OptionPricingQueryParams(QueryParams):
    """옵션 가격 계산"""

    option_type: OptionType = Field(description="옵션 타입 (call · put)")
    exercise_style: ExerciseStyle = Field(default="european", description="행사 방식 (european · american)")
    engine: PricingEngine = Field(default="analytic", description="가격 엔진 (analytic=Black-Scholes · binomial=CRR · mc=Monte Carlo)")
    spot: float = Field(gt=0, description="기초자산 현재가")
    strike: float = Field(gt=0, description="행사가")
    expiry: date_type = Field(description="만기일")
    evaluation_date: Optional[date_type] = Field(default=None, description="평가일 (기본: 오늘)")
    risk_free_rate: float = Field(default=0.04, description="무위험 이자율 (연율, 소수)")
    dividend_yield: float = Field(default=0.0, description="배당 수익률 (연율, 소수)")
    volatility: float = Field(gt=0, description="변동성 (연율, 소수)")
    day_count: Literal["act365", "act360", "30_360"] = Field(default="act365", description="일수 계산 방식")
    mc_samples: int = Field(default=10000, ge=1, description="MC 시뮬레이션 샘플 수 (engine=mc)")
    binomial_steps: int = Field(default=200, ge=1, description="이항 트리 스텝 수 (engine=binomial)")


class OptionPricingData(Data):
    option_type: OptionType = Field(description="옵션 타입")
    exercise_style: ExerciseStyle = Field(description="행사 방식")
    engine: PricingEngine = Field(description="사용한 엔진")
    spot: float = Field(description="기초자산 현재가")
    strike: float = Field(description="행사가")
    expiry: date_type = Field(description="만기일")
    days_to_expiry: int = Field(description="만기까지 잔존일수")
    time_to_expiry: float = Field(description="만기까지 잔존년수 (day_count 기준)")
    risk_free_rate: float = Field(description="무위험 이자율")
    dividend_yield: float = Field(description="배당 수익률")
    volatility: float = Field(description="변동성")
    npv: float = Field(description="옵션 이론가")
    delta: Optional[float] = Field(default=None, description="델타 (∂V/∂S)")
    gamma: Optional[float] = Field(default=None, description="감마 (∂²V/∂S²)")
    theta: Optional[float] = Field(default=None, description="세타 (∂V/∂t, 연율)")
    vega: Optional[float] = Field(default=None, description="베가 (변동성 1%p 당)")
    rho: Optional[float] = Field(default=None, description="로 (금리 1%p 당)")
    intrinsic_value: float = Field(description="내재가치")
    time_value: float = Field(description="시간가치 (이론가 - 내재가치)")
