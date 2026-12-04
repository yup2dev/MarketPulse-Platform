"""표준 모델 CapacityUtilization — 제조업 가동률 · 생산능력 지수.

산업 지표 공통 꼴(industry_indicator)을 상속한다 — 어느 소스든 갖는 칸만.
"""
from MarketPulsePlatform.core.standard_models.industry_indicator import IndicatorData, IndicatorQueryParams


class CapacityUtilizationQueryParams(IndicatorQueryParams):
    """산업별 제조업 가동률"""


class CapacityUtilizationData(IndicatorData):
    pass
