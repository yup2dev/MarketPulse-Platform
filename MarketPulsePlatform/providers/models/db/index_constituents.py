"""db 지수 편입 종목 — 상태판 마스터(MBS_IN_STBD_MST)에서 그 지수 출처(data_source)로 적재된 활성 주식."""
from typing import Any, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STBD_MST
from MarketPulsePlatform.core.standard_models.index_constituents import IndexConstituentsData, IndexConstituentsQueryParams

#: 지수 이름 → 마스터의 data_source (배치가 적재할 때 적는 값)
INDEX_SOURCES = {"sp500": "github_sp500", "nasdaq100": "github_nasdaq100", "dow30": "github_dow30"}


class DbIndexConstituentsQueryParams(IndexConstituentsQueryParams):
    """DB Index Members Query."""

    __json_schema_extra__ = {"symbol": {"choices": list(INDEX_SOURCES)}}

    symbol: str = Field(description="지수 이름 (sp500 · nasdaq100 · dow30)")

    @field_validator("symbol", mode="before")
    @classmethod
    def _known(cls, v: Any) -> str:
        name = str(v or "").lower()
        if name not in INDEX_SOURCES:
            raise ValueError(f"모르는 지수: {v}. 가능: {', '.join(INDEX_SOURCES)}")
        return name


class DbIndexConstituentsData(IndexConstituentsData):
    sub_sector: Optional[str] = Field(default=None, description="하위 섹터 (마스터의 industry)")
    date_first_added: Optional[str] = Field(default=None, description="편입일 (마스터의 start_date)")


class DbIndexConstituentsFetcher(DbFetcher[DbIndexConstituentsQueryParams, list[DbIndexConstituentsData]]):
    """DbIndexConstituents Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndexConstituentsQueryParams:
        return DbIndexConstituentsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndexConstituentsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_STBD_MST
        rows = db.query(t).filter(t.data_source == INDEX_SOURCES[query.symbol], t.is_active.is_(True), t.asset_type == "stock").all()
        return [
            {"symbol": r.ticker_cd, "name": r.ticker_nm, "sector": r.sector, "sub_sector": r.industry,
             "date_first_added": r.start_date.isoformat() if r.start_date else None}
            for r in rows
        ]

    @staticmethod
    def transform_data(query: DbIndexConstituentsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbIndexConstituentsData]:
        return [DbIndexConstituentsData.model_validate(d) for d in data]
