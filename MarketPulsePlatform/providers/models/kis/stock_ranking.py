"""KIS 국내주식 실시간 순위 — 전 상장종목을 KIS 서버가 정렬해 상위 N개를 준다 (국내 · 원화 전용).

공식 문서: https://apiportal.koreainvestment.com — 국내주식 순위분석
  gainers · losers      → 등락률 순위  /uapi/domestic-stock/v1/ranking/fluctuation    (FHPST01700000)
  volume · trade_value  → 거래량 순위  /uapi/domestic-stock/v1/quotations/volume-rank (FHPST01710000)
행은 표준 StockRanking 꼴 {stk_cd, stk_nm, curr, sector, close_price, change_rate, volume, trade_value} — db 순위와 같다.
TODO(라이브 검증): FID 파라미터 · output 필드명은 KIS 최신 문서 · 실응답으로 확인.
"""
from typing import Any, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_keys
from MarketPulsePlatform.providers.models.kis.utils.helpers import MARKET_ISCD, kis_get, normalize, ranking_params
from MarketPulsePlatform.core.standard_models.stock_ranking import StockRankingData, StockRankingQueryParams


class KisStockRankingQueryParams(StockRankingQueryParams):
    """기간은 당일(1d)만 — 정렬은 KIS 서버가 한다."""

    __json_schema_extra__ = {"market": {"choices": list(MARKET_ISCD)}}

    sort_by: Literal["gainers", "losers", "volume", "trade_value"] = Field(default="gainers", description="정렬")  # type: ignore[assignment]
    market: str = Field(default="domestic", description="all · domestic · kospi · kosdaq")
    limit: int = Field(default=50, ge=1, description="최대 종목 수")  # type: ignore[assignment]


class KisStockRankingData(StockRankingData):
    volume: Optional[int] = Field(default=None, description="누적 거래량")
    trade_value: Optional[float] = Field(default=None, description="누적 거래대금")


class KisStockRankingFetcher(ApiFetcher[KisStockRankingQueryParams, list[KisStockRankingData]]):
    """KisStockRanking Fetcher."""

    cache_ttl = 0   # 실시간 순위 — 캐시하지 않는다

    @staticmethod
    def transform_query(params: dict[str, Any]) -> KisStockRankingQueryParams:
        return KisStockRankingQueryParams(**params)

    @staticmethod
    async def aextract_data(query: KisStockRankingQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        appkey, appsecret = require_keys(credentials, "kis", "appkey", "appsecret")
        env = (credentials or {}).get("kis_env") or "real"
        (path, tr_id), params = ranking_params(query.sort_by, MARKET_ISCD.get(query.market, "0000"))
        data = await kis_get(path, tr_id, params, appkey, appsecret, env)
        return [normalize(item) for item in (data or {}).get("output") or []][: query.limit]

    @staticmethod
    def transform_data(query: KisStockRankingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[KisStockRankingData]:
        return [KisStockRankingData.model_validate(d) for d in data]
