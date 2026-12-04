"""db 퀀트 산출물 — MBS_IN_QUANT_SNAPSHOT 한 행 (payload = 행 목록 JSON, meta = 덧붙는 값 JSON).

서버는 학습하지 않는다 — 로컬 배치(build_quant)가 적재한 값을 그대로 낸다. 적재 전이면 빈 결과 + metadata.loaded=False.
"""
import json
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher, MetaResult
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_QUANT_SNAPSHOT
from MarketPulsePlatform.core.standard_models.quant_snapshot import QuantSnapshotData, QuantSnapshotQueryParams


class DbQuantSnapshotQueryParams(QuantSnapshotQueryParams):
    pass


class DbQuantSnapshotData(QuantSnapshotData):
    pass


class DbQuantSnapshotFetcher(DbFetcher[DbQuantSnapshotQueryParams, list[DbQuantSnapshotData]]):
    """DbQuantSnapshot Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbQuantSnapshotQueryParams:
        return DbQuantSnapshotQueryParams(**params)

    @staticmethod
    def extract_data(query: DbQuantSnapshotQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        t = MBS_IN_QUANT_SNAPSHOT
        row = db.query(t).filter(t.universe == query.universe, t.dataset == query.dataset).first()
        metadata: dict[str, Any] = {"universe": query.universe, "loaded": row is not None}
        if row is None:
            return {"rows": [], "metadata": metadata}
        metadata.update(json.loads(row.meta) if row.meta else {})
        metadata["as_of"] = row.base_ymd.isoformat()
        return {"rows": json.loads(row.payload), "metadata": metadata}

    @staticmethod
    def transform_data(query: DbQuantSnapshotQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[DbQuantSnapshotData]]:
        return MetaResult(result=[DbQuantSnapshotData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])