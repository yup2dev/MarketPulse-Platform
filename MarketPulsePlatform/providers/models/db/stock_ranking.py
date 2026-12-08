"""db 종목 순위 — 배치(market_stats)가 미리 계산한 기간 수익률(MBS_IN_STK_PERIOD_RTN)을 읽어 정렬만 한다.

volume 은 그 종목 기준일의 일봉 거래량, trade_value 는 거래량 × 종가를 원화로 맞춘 값
(달러 종목은 그 날 또는 그 전의 USDKRW 로 환산 — kis 순위의 거래대금과 같은 단위). 배치가 같은 테이블에 적어 둔다.
배치가 적지 않은 행만 일봉(MBS_IN_STK_STBD)에서 찾는다 (옛 행 — 큰 조회라 평소에는 하지 않는다).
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


#: 한 날짜에 필요한 종목이 이보다 많으면 그 날 행을 통째로 읽는다 (기준일 색인). 적으면 (종목, 날짜) 고유 색인으로 그 종목만
WHOLE_DAY = 500


def daily_volumes(db: Any, by_day: dict[Any, list[str]]) -> dict[tuple[str, Any], int]:
    """(종목, 기준일) → 그 날 일봉 거래량. 종목마다 기준일이 다르다 (미국 · 한국 장 마감, 늦게 받은 종목).

    기준일이 여러 날이라 base_ymd IN (...) 으로 읽으면 날마다 전 종목(×1.4만)을 읽는다 — 날마다 필요한 만큼만 읽는다.
    """
    d = MBS_IN_STK_STBD
    out: dict[tuple[str, Any], int] = {}
    for day, codes in by_day.items():
        need = set(codes)
        if len(codes) > WHOLE_DAY:
            q = db.query(d.stk_cd, d.volume).filter(d.base_ymd == day, d.volume.isnot(None))
            out.update({(cd, day): vol for cd, vol in q if cd in need})
            continue
        for i in range(0, len(codes), WHOLE_DAY):
            q = db.query(d.stk_cd, d.volume).filter(d.base_ymd == day, d.stk_cd.in_(codes[i:i + WHOLE_DAY]), d.volume.isnot(None))
            out.update({(cd, day): vol for cd, vol in q})
    return out


class DbStockRankingFetcher(DbFetcher[DbStockRankingQueryParams, list[DbStockRankingData]]):
    """DbStockRanking Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbStockRankingQueryParams:
        return DbStockRankingQueryParams(**params)

    @staticmethod
    def extract_data(query: DbStockRankingQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_STK_PERIOD_RTN
        rows = (
            db.query(t.stk_cd, t.stk_nm, t.sector, t.curr, t.close_price, t.change_rate, t.base_ymd, t.volume, t.trade_value)
            .filter(t.period == query.period, t.close_price.isnot(None))
            .all()
        )
        by_day: dict[Any, list[str]] = {}
        for r in rows:
            if r.volume is None:
                by_day.setdefault(r.base_ymd, []).append(r.stk_cd)
        volumes = daily_volumes(db, by_day) if by_day else {}
        usdkrw = {day: (fx.rate if (fx := latest_fx(db, "USDKRW", day)) else None) for day in by_day}
        out = []
        for cd, nm, sector, curr, close, chg, day, vol, value in rows:
            curr = curr or "USD"
            if vol is None:
                vol = volumes.get((cd, day))
                rate = 1.0 if curr == "KRW" else to_float(usdkrw.get(day)) if curr == "USD" else None
                value = float(vol) * float(close) * rate if vol is not None and rate else None
            out.append({"stk_cd": cd, "stk_nm": nm or cd, "curr": curr, "sector": sector or "",
                        "close_price": float(close), "change_rate": to_float(chg),
                        "volume": int(vol) if vol is not None else None,
                        "trade_value": round(float(value)) if value is not None else None})
        out = rank((r for r in out if in_market(r, query.market)), query.sort_by)
        return out[: query.limit] if query.limit else out

    @staticmethod
    def transform_data(query: DbStockRankingQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbStockRankingData]:
        return [DbStockRankingData.model_validate(d) for d in data]