"""db 종목 순위 — 배치(build_market_stats)가 미리 계산한 기간 수익률(MBS_IN_STK_PERIOD_RTN)을 읽어 정렬만 한다.

상태판 적재에 거래량이 없어 volume · trade_value 칸이 없다 (거래량 정렬은 kis 실시간 순위로).
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import to_float
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STK_PERIOD_RTN
from MarketPulsePlatform.core.standard_models.stock_ranking import (
    StockRankingData, StockRankingQueryParams, in_market, rank,
)


class DbStockRankingQueryParams(StockRankingQueryParams):
    pass


class DbStockRankingData(StockRankingData):
    sector: Optional[str] = Field(default=None, description="섹터")


class DbStockRankingFetcher(DbFetcher[DbStockRankingQueryParams, list[DbStockRankingData]]):
    """DbStockRanking Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbStockRankingQueryParams:
        return DbStockRankingQueryParams(**params)

    @staticmethod
    def extract_data(query: DbStockRankingQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_STK_PERIOD_RTN
        rows = (
            db.query(t.stk_cd, t.stk_nm, t.sector, t.curr, t.close_price, t.change_rate)
            .filter(t.period == query.period, t.close_price.isnot(None))
            .all()
        )
        out = [
            {"stk_cd": cd, "stk_nm": nm or cd, "curr": curr or "USD", "sector": sector or "",
             "close_price": float(close), "change_rate": to_float(chg)}
            for cd, nm, sector, curr, close, chg in rows
        ]
        out = rank((r for r in out if in_market(r, query.market)), query.sort_by)
        return out[: query.limit] if query.limit else out

    @staticmethod
    def transform_data(query: DbStockRankingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbStockRankingData]:
        return [DbStockRankingData.model_validate(d) for d in data]