"""db 환율 — 배치(collect_fx)가 적재한 일별 환율(MBS_IN_FX_STBD). 요청 때 외부 API 를 부르지 않는다.

적재된 쌍이 없으면 역방향 쌍으로 계산한다 (KRW→USD = 1 / USDKRW). 같은 통화면 1.
"""
from typing import Any, Optional

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import latest_fx, to_float
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_FX_STBD
from MarketPulsePlatform.core.standard_models.fx_rate import FxRateData, FxRateQueryParams


class DbFxRateQueryParams(FxRateQueryParams):
    pass


class DbFxRateData(FxRateData):
    pass


class DbFxRateFetcher(DbFetcher[DbFxRateQueryParams, list[DbFxRateData]]):
    """DbFxRate Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbFxRateQueryParams:
        return DbFxRateQueryParams(**params)

    @staticmethod
    def extract_data(query: DbFxRateQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        pair = {"base_currency": query.base, "counter_currency": query.quote}
        if query.base == query.quote:
            return [{**pair, "date": query.date, "rate": 1.0}]
        row = latest_fx(db, f"{query.base}{query.quote}", query.date)
        if row is not None:
            return [{**pair, "date": row.base_ymd, "rate": to_float(row.rate), "change_percent": to_float(row.change_rate)}]
        row = latest_fx(db, f"{query.quote}{query.base}", query.date)
        if row is not None and to_float(row.rate):
            chg = to_float(row.change_rate)
            # 역방향 등락률: (1/r1)/(1/r0) - 1 = 1/(1+c) - 1
            inv_chg = round((1 / (1 + chg / 100) - 1) * 100, 4) if chg is not None and chg != -100 else None
            return [{**pair, "date": row.base_ymd, "rate": 1 / to_float(row.rate), "change_percent": inv_chg, "inverted": True}]
        return []

    @staticmethod
    def transform_data(query: DbFxRateQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbFxRateData]:
        return [DbFxRateData.model_validate(d) for d in data]