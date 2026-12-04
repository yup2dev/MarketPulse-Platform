"""표준 모델 ProductTrade — SITC 품목별 수출입액 (달러).

산업 지표 공통 꼴(industry_indicator)을 상속한다 — 어느 소스든 갖는 칸만.
"""
from MarketPulsePlatform.core.standard_models.industry_indicator import IndicatorData, IndicatorQueryParams


class ProductTradeQueryParams(IndicatorQueryParams):
    """품목별 수출입액"""


class ProductTradeData(IndicatorData):
    pass
