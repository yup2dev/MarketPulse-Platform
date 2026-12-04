"""표준 모델 QuantSnapshot — 배치가 산출한 퀀트 결과 한 묶음.

dataset 마다 칸이 다르다 — 행은 적재된 칸을 그대로 둔다 (Data 는 모르는 칸을 버리지 않는다).
"""
from typing import Literal

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams

QuantDataset = Literal["factors", "factor_returns", "quantiles", "models", "regimes", "signals"]


class QuantSnapshotQueryParams(QueryParams):
    """퀀트 산출물"""

    dataset: QuantDataset = Field(description="산출물")
    universe: str = Field(default="sp500", max_length=30, description="유니버스")


class QuantSnapshotData(Data):
    """dataset 마다 칸이 다르다."""
