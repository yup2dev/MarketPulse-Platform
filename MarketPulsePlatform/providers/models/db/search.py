"""db 종목 검색 — 상태판 마스터(MBS_IN_STBD_MST)에서 코드 · 이름으로 (국내 · 해외 같이). 표준 모델 EquitySearch 의 db 구현.

화면의 종목 고르기(머리줄 종목 선택 · 차트 종목 입력)가 쓴다. 활성 종목만, 코드가 맞는 것부터 (utils/helpers.search_rank).
"""
from typing import Any, Optional

from pydantic import Field
from sqlalchemy import func, or_

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.core.standard_models.equity_search import EquitySearchData, EquitySearchQueryParams
from MarketPulsePlatform.providers.models.db.utils.helpers import search_rank, search_row
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STBD_MST

#: 순서를 매기기 전에 DB 에서 꺼내 볼 행 수
CANDIDATES = 300


class DbEquitySearchQueryParams(EquitySearchQueryParams):
    """DbEquitySearch Query."""

    country: Optional[str] = Field(default=None, description="국가 (예: US, KR) — 비우면 전부")


class DbEquitySearchData(EquitySearchData):
    """DbEquitySearch Data."""

    country: Optional[str] = Field(default=None, description="국가")
    asset_type: Optional[str] = Field(default=None, description="자산 유형 (stock · etf …)")


class DbEquitySearchFetcher(DbFetcher[DbEquitySearchQueryParams, list[DbEquitySearchData]]):
    """DbEquitySearch Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbEquitySearchQueryParams:
        return DbEquitySearchQueryParams(**params)

    @staticmethod
    def extract_data(query: DbEquitySearchQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        text = query.query.strip()
        if not text:
            return []
        t = MBS_IN_STBD_MST
        q = db.query(t).filter(t.is_active.is_(True)).filter(or_(
            func.upper(t.ticker_cd).like(f"{text.upper()}%"),
            func.upper(t.ticker_nm).like(f"%{text.upper()}%"),
        ))
        if query.country:
            q = q.filter(t.country == query.country)
        rows = [r.to_dict() for r in q.limit(CANDIDATES).all()]
        rows.sort(key=lambda r: search_rank(r, text))
        return [search_row(r) for r in rows[:query.limit]]

    @staticmethod
    def transform_data(query: DbEquitySearchQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbEquitySearchData]:
        return [DbEquitySearchData.model_validate(d) for d in data]
