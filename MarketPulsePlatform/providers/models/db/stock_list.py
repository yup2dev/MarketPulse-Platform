"""db 종목 목록 — 상태판 마스터(MBS_IN_STBD_MST) 우선, 비어 있으면 일별 시세(MBS_IN_STK_STBD)의 종목으로."""
import logging
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import codes, stock_list_row
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STBD_MST, MBS_IN_STK_STBD
from MarketPulsePlatform.core.standard_models.stock_list import StockListData, StockListQueryParams

log = logging.getLogger(__name__)


class DbStockListQueryParams(StockListQueryParams):
    """마스터 필터 — 관심종목 · 산업 화면이 종목 몇 개 또는 한 섹터만 고를 때."""

    symbols: Optional[str] = Field(default=None, description="종목 코드 (쉼표로 여러 개)")
    country: Optional[str] = Field(default=None, description="국가 (예: US, KR)")
    sector: Optional[str] = Field(default=None, description="섹터")
    industry: Optional[str] = Field(default=None, description="산업")


class DbStockListData(StockListData):
    industry: Optional[str] = Field(default=None, description="산업")


class DbStockListFetcher(DbFetcher[DbStockListQueryParams, list[DbStockListData]]):
    """DbStockList Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbStockListQueryParams:
        return DbStockListQueryParams(**params)

    @staticmethod
    def extract_data(query: DbStockListQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        wanted = codes(query.symbols, upper=True)
        filtered = bool(wanted or query.country or query.sector or query.industry)
        try:
            q = db.query(MBS_IN_STBD_MST)
            if query.active_only:
                q = q.filter(MBS_IN_STBD_MST.is_active.is_(True))
            if wanted:
                q = q.filter(MBS_IN_STBD_MST.ticker_cd.in_(wanted))
            for col in ("country", "sector", "industry"):
                if getattr(query, col):
                    q = q.filter(getattr(MBS_IN_STBD_MST, col) == getattr(query, col))
            rows = [r.to_dict() for r in q.all()]
            if rows or filtered:
                return [stock_list_row(r) for r in rows]
        except Exception as exc:   # 마스터 테이블이 없는 DB — 시세 테이블로
            log.warning("[db StockList] mbs_in_stbd_mst 조회 실패 — 시세 테이블로: %s", exc)
            db.rollback()

        t = MBS_IN_STK_STBD
        return [
            stock_list_row({"ticker_cd": r.stk_cd, "ticker_nm": r.stk_nm, "curr": r.curr, "sector": r.sector})
            for r in db.query(t.stk_cd, t.stk_nm, t.curr, t.sector).distinct().all()
            if r.stk_cd
        ]

    @staticmethod
    def transform_data(query: DbStockListQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbStockListData]:
        return [DbStockListData.model_validate(d) for d in data]