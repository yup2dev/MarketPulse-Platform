"""표준 모델 FedOdds — 다가오는 FOMC 회의마다 결과별 확률 (1행 = 회의 하나의 결과 하나)."""
from datetime import date as date_type

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class FedOddsQueryParams(QueryParams):
    """다가오는 FOMC 회의의 금리 결정 확률"""


class FedOddsData(Data):
    meeting: date_type = Field(description="회의 끝나는 날 (미국 날짜)")
    outcome: str = Field(description="결과 — C26 25bp 넘게 인하 · C25 25bp 인하 · H0 동결 · H25 25bp 인상 · H26 25bp 넘게 인상")
    probability: float = Field(description="확률 (0~1, 회의마다 합이 1)")
