"""db 종목 관계 — 배치(load_all_relations)가 적재한 공급망 · 경쟁 · 지분 관계(MBS_IN_STK_RELATIONS)."""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STK_RELATIONS
from MarketPulsePlatform.core.standard_models.company_relations import CompanyRelationsData, CompanyRelationsQueryParams

#: 신뢰도를 적지 않은 관계 (배치가 근거 없이 넣은 관계)
DEFAULT_CONFIDENCE = 0.85


class DbCompanyRelationsQueryParams(CompanyRelationsQueryParams):
    pass


class DbCompanyRelationsData(CompanyRelationsData):
    pass


class DbCompanyRelationsFetcher(DbFetcher[DbCompanyRelationsQueryParams, list[DbCompanyRelationsData]]):
    """DbCompanyRelations Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbCompanyRelationsQueryParams:
        return DbCompanyRelationsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbCompanyRelationsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return [
            {"symbol": r.related_cd, "name": r.related_nm or r.related_cd, "relation_type": r.relation_type,
             "detail": r.detail or "", "confidence": float(r.confidence) if r.confidence else DEFAULT_CONFIDENCE,
             "data_source": r.data_source}
            for r in db.query(MBS_IN_STK_RELATIONS).filter_by(stk_cd=query.symbol).all()
        ]

    @staticmethod
    def transform_data(query: DbCompanyRelationsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbCompanyRelationsData]:
        return [DbCompanyRelationsData.model_validate(d) for d in data]
