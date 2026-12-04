"""db 리서치 보고서 — PDF 업로드로 적재된 보고서(MBS_IN_RESEARCH_RPT) 목록. 본문은 앞부분만 낸다."""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_RESEARCH_RPT
from MarketPulsePlatform.core.standard_models.research_reports import ResearchReportsData, ResearchReportsQueryParams

#: 본문 발췌 길이
EXCERPT_LEN = 500


class DbResearchReportsQueryParams(ResearchReportsQueryParams):
    pass


class DbResearchReportsData(ResearchReportsData):
    pass


class DbResearchReportsFetcher(DbFetcher[DbResearchReportsQueryParams, list[DbResearchReportsData]]):
    """DbResearchReports Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbResearchReportsQueryParams:
        return DbResearchReportsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbResearchReportsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_RESEARCH_RPT
        q = db.query(t)
        if query.symbol:
            q = q.filter(t.symbol == query.symbol.upper())
        if query.report_type:
            q = q.filter(t.report_type == query.report_type)
        q = q.order_by(t.published_date.desc().nullslast(), t.created_at.desc()).limit(query.limit)
        return [{**r.to_dict(), "excerpt": (r.content_text or "")[:EXCERPT_LEN] or None} for r in q.all()]

    @staticmethod
    def transform_data(query: DbResearchReportsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbResearchReportsData]:
        return [DbResearchReportsData.model_validate(d) for d in data]
