"""표준 모델 BondYieldBenchmark — 채권 벤치마크 수익률 스냅샷 (만기 · 상품별 1행)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class BondYieldBenchmarkQueryParams(QueryParams):
    """채권 벤치마크 수익률"""


class BondYieldBenchmarkData(Data):
    ticker_cd: str = Field(description="벤치마크 코드")
    ticker_nm: str = Field(description="벤치마크 이름")
    asset_type: str = Field(default="bond", description="자산 유형")
    bond_type: Optional[str] = Field(default=None, description="채권 유형 (treasury · corporate · msb · cd · call …)")
    maturity: Optional[str] = Field(default=None, description="만기 (예: 1Y, 3M, 30D)")
    yield_rate: Optional[float] = Field(default=None, description="수익률 (%)")
    country: Optional[str] = Field(default=None, description="국가 코드")
    curr: Optional[str] = Field(default=None, description="통화")
    is_active: bool = Field(default=True, description="활성 여부")
