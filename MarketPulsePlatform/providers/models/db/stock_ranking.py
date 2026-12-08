"""db 종목 순위 — 배치(market_stats)가 미리 계산한 기간 수익률(MBS_IN_STK_PERIOD_RTN)을 읽어 정렬만 한다.

volume 은 그 종목 기준일의 일봉(MBS_IN_STK_STBD) 거래량, trade_value 는 거래량 × 종가를 원화로 맞춘 값
(달러 종목은 그 날 또는 그 전의 USDKRW 로 환산 — kis 순위의 거래대금과 같은 단위). 환율이 없으면 달러 종목의 거래대금은 비운다.
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import latest_fx, to_float
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STK_PERIOD_RTN, MBS_IN_STK_STBD
from MarketPulsePlatform.core.standard_models.stock_ranking import (
    StockRankingData, StockRankingQueryParams, in_market, rank,
)


class DbStockRankingQueryParams(StockRankingQueryParams):
    pass


class DbStockRankingData(StockRankingData):
    sector: Optional[str] = Field(default=None, description="섹터")
    volume: Optional[int] = Field(default=None, description="기준일 거래량")
    trade_value: Optional[float] = Field(default=None, description="기준일 거래대금 (원 환산)")


class DbStockRankingFetcher(DbFetcher[DbStockRankingQueryParams, list[DbStockRankingData]]):
    """DbStockRanking Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbStockRankingQueryParams:
        return DbStockRankingQueryParams(**params)

    @staticmethod
    def extract_data(query: DbStockRankingQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_STK_PERIOD_RTN
        rows = (
            db.query(t.stk_cd, t.stk_nm, t.sector, t.curr, t.close_price, t.change_rate, t.base_ymd)
            .filter(t.period == query.period, t.close_price.isnot(None))
            .all()
        )
        days = sorted({r.base_ymd for r in rows})
        d = MBS_IN_STK_STBD
        volumes = {(cd, day): vol for cd, day, vol in
                   db.query(d.stk_cd, d.base_ymd, d.volume).filter(d.base_ymd.in_(days), d.volume.isnot(None))} if days else {}
        usdkrw = {day: (fx.rate if (fx := latest_fx(db, "USDKRW", day)) else None) for day in days}
        out = []
        for cd, nm, sector, curr, close, chg, day in rows:
            curr = curr or "USD"
            vol = volumes.get((cd, day))
            rate = 1.0 if curr == "KRW" else to_float(usdkrw.get(day)) if curr == "USD" else None
            out.append({"stk_cd": cd, "stk_nm": nm or cd, "curr": curr, "sector": sector or "",
                        "close_price": float(close), "change_rate": to_float(chg),
                        "volume": int(vol) if vol is not None else None,
                        "trade_value": round(float(vol) * float(close) * rate) if vol is not None and rate else None})
        out = rank((r for r in out if in_market(r, query.market)), query.sort_by)
        return out[: query.limit] if query.limit else out

    @staticmethod
    def transform_data(query: DbStockRankingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbStockRankingData]:
        return [DbStockRankingData.model_validate(d) for d in data]