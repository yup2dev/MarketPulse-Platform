"""db 시세 — 배치가 적재한 일별 시세(MBS_IN_STK_STBD)의 종목별 마지막 행. 실시간이 아니다 (마지막 적재일 종가)."""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field
from sqlalchemy import func

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import codes, to_float
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STK_STBD
from MarketPulsePlatform.core.standard_models.equity_quote import EquityQuoteData, EquityQuoteQueryParams


class DbEquityQuoteQueryParams(EquityQuoteQueryParams):
    pass


class DbEquityQuoteData(EquityQuoteData):
    currency: Optional[str] = Field(default=None, description="통화")
    date: Optional[date_type] = Field(default=None, description="적재 기준일")
    sector: Optional[str] = Field(default=None, description="섹터")


class DbEquityQuoteFetcher(DbFetcher[DbEquityQuoteQueryParams, list[DbEquityQuoteData]]):
    """DbEquityQuote Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbEquityQuoteQueryParams:
        return DbEquityQuoteQueryParams(**params)

    @staticmethod
    def extract_data(query: DbEquityQuoteQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        wanted = codes(query.symbol)
        if not wanted:
            return []
        t = MBS_IN_STK_STBD
        last = (
            db.query(t.stk_cd, func.max(t.base_ymd).label("d"))
            .filter(t.stk_cd.in_(wanted))
            .group_by(t.stk_cd)
            .subquery()
        )
        rows = db.query(t).join(last, (t.stk_cd == last.c.stk_cd) & (t.base_ymd == last.c.d)).all()
        return [
            {"symbol": r.stk_cd, "name": r.stk_nm, "last_price": to_float(r.close_price), "change_percent": to_float(r.change_rate),
             "volume": r.volume, "currency": r.curr, "sector": r.sector, "date": r.base_ymd}
            for r in rows
        ]

    @staticmethod
    def transform_data(query: DbEquityQuoteQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbEquityQuoteData]:
        return [DbEquityQuoteData.model_validate(d) for d in data]
