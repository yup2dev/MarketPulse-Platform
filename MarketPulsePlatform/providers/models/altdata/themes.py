"""대안 데이터 테마 — 모아 둔 원자료로 만든 시계열 하나. 표준 모델 ThemeSeries 의 altdata 구현.

원출처: FINRA · IMF PortWatch · 뉴욕 연준 · 미 재무부 · CFTC · Kalshi · Epoch AI · 대만 증권거래소 · DefiLlama · OFR (DatasetCatalog 에 주소)
받아 오기: 로컬 SQLite 에서 원자료를 읽어 평균 · 증감률 · 합계를 계산한다 (utils/helpers)
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ComputeFetcher, MetaResult
from MarketPulsePlatform.core.standard_models.theme_series import ThemeSeriesData, ThemeSeriesQueryParams
from MarketPulsePlatform.providers.models.altdata.utils.themes import THEME_CHOICES, theme_table


class AltdataThemeSeriesQueryParams(ThemeSeriesQueryParams):
    """ALTDATA ThemeSeries Query."""

    __json_schema_extra__ = {"theme": {"choices": THEME_CHOICES}}

    theme: Literal["margin_debt", "chokepoints", "net_liquidity", "repo_rates", "treasury_shorts", "fed_odds", "ai_datacenters",
                   "taiwan_revenue", "stablecoins", "stress"] = Field(default="margin_debt", description="테마")


class AltdataThemeSeriesData(ThemeSeriesData):
    """ALTDATA ThemeSeries Data."""


class AltdataThemeSeriesFetcher(ComputeFetcher[AltdataThemeSeriesQueryParams, list[AltdataThemeSeriesData]]):
    """ALTDATA ThemeSeries Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> AltdataThemeSeriesQueryParams:
        return AltdataThemeSeriesQueryParams(**params)

    @staticmethod
    def extract_data(query: AltdataThemeSeriesQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        return theme_table(query.theme)

    @staticmethod
    def transform_data(query: AltdataThemeSeriesQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[AltdataThemeSeriesData]]:
        return MetaResult(result=[AltdataThemeSeriesData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])
