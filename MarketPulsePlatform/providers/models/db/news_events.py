"""db 뉴스 이벤트 — 크롤 worker 가 분석한 기사(MBS_PROC_ARTICLE)를 원문(MBS_IN_ARTICLE)과 붙인다."""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import to_float
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_ARTICLE, MBS_PROC_ARTICLE
from MarketPulsePlatform.core.standard_models.news_events import NewsEventsData, NewsEventsQueryParams


class DbNewsEventsQueryParams(NewsEventsQueryParams):
    pass


class DbNewsEventsData(NewsEventsData):
    pass


class DbNewsEventsFetcher(DbFetcher[DbNewsEventsQueryParams, list[DbNewsEventsData]]):
    """DbNewsEvents Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbNewsEventsQueryParams:
        return DbNewsEventsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbNewsEventsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        p, a = MBS_PROC_ARTICLE, MBS_IN_ARTICLE
        q = db.query(p, a).join(a, p.news_id == a.news_id)
        if query.symbol:
            q = q.filter(p.stk_cd == query.symbol.upper())
        if query.start_date:
            q = q.filter(p.base_ymd >= query.start_date)
        if query.end_date:
            q = q.filter(p.base_ymd <= query.end_date)
        return [
            {"date": proc.base_ymd, "symbol": proc.stk_cd, "title": art.title, "summary": proc.summary_text,
             "sentiment_score": to_float(proc.sentiment_score), "price_impact": to_float(proc.price_impact),
             "match_score": to_float(proc.match_score), "price": to_float(proc.price), "source": art.source_cd,
             "url": art.url, "publish_dt": art.publish_dt}
            for proc, art in q.order_by(p.base_ymd.desc()).limit(query.limit).all()
        ]

    @staticmethod
    def transform_data(query: DbNewsEventsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbNewsEventsData]:
        return [DbNewsEventsData.model_validate(d) for d in data]
