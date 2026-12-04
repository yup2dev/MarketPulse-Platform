"""표준 모델 MiningManufacturingIndex — 광공업 생산 · 출하 · 재고 지수 (2020=100).

산업 지표 공통 꼴(industry_indicator)을 상속한다 — 어느 소스든 갖는 칸만.
"""
from MarketPulsePlatform.core.standard_models.industry_indicator import IndicatorData, IndicatorQueryParams


class MiningManufacturingIndexQueryParams(IndicatorQueryParams):
    """산업별 광공업 생산지수"""


class MiningManufacturingIndexData(IndicatorData):
    pass
