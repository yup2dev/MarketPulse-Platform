"""db 섹터 요약 — 배치(market_stats)가 미리 묶어 둔 MBS_IN_SECTOR_PERF.

S&P 500 묶음(universe 'sp500')이 있으면 그것, 없으면 프로필 전체('all'). 섹터는 시가총액 합 큰 순,
종목은 적재된 시총 순 목록에서 top 개 (종목마다 마지막 거래일 등락률 change_pct).
"""
import json
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_SECTOR_PERF
from MarketPulsePlatform.core.standard_models.sector_performance import SectorPerformanceData, SectorPerformanceQueryParams

#: 앞에 있는 것이 우선
UNIVERSES = ("sp500", "all")


class DbSectorPerformanceQueryParams(SectorPerformanceQueryParams):
    pass


class DbSectorPerformanceData(SectorPerformanceData):
    pass


class DbSectorPerformanceFetcher(DbFetcher[DbSectorPerformanceQueryParams, list[DbSectorPerformanceData]]):
    """DbSectorPerformance Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbSectorPerformanceQueryParams:
        return DbSectorPerformanceQueryParams(**params)

    @staticmethod
    def extract_data(query: DbSectorPerformanceQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_SECTOR_PERF
        for universe in UNIVERSES:
            rows = db.query(t).filter(t.universe == universe).all()
            if rows:
                groups = [
                    {"sector": r.sector, "count": r.stock_count, "total_market_cap": float(r.total_market_cap or 0),
                     "stocks": json.loads(r.stocks or "[]")[: query.top]}
                    for r in rows
                ]
                return sorted(groups, key=lambda g: g["total_market_cap"], reverse=True)
        return []

    @staticmethod
    def transform_data(query: DbSectorPerformanceQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbSectorPerformanceData]:
        return [DbSectorPerformanceData.model_validate(d) for d in data]