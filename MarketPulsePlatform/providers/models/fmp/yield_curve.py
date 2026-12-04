"""FMP 미 국채 수익률 곡선 — /treasury-rates?from=&to= (기준일 앞 10일 중 마지막 날의 만기별 금리).

MarketPulse 의 BondPrices(개별 채권 가격)는 FMP 에 해당 API 가 없어, FMP 가 주는 국채 금리를 수익률 곡선으로 낸다.

공식 문서: https://site.financialmodelingprep.com/developer/docs/stable — 키: fmp_api_key (환경 변수 FMP_API_KEY)
"""
from datetime import date, timedelta
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.core.standard_models.yield_curve import YieldCurveData, YieldCurveQueryParams
from MarketPulsePlatform.providers.models.fmp.utils.helpers import check, treasury_curve_rows, url


class FmpYieldCurveQueryParams(YieldCurveQueryParams):
    """FMP YieldCurve Query."""


class FmpYieldCurveData(YieldCurveData):
    """FMP YieldCurve Data."""


class FmpYieldCurveFetcher(ApiFetcher[FmpYieldCurveQueryParams, list[FmpYieldCurveData]]):
    """FMP YieldCurve Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> FmpYieldCurveQueryParams:
        return FmpYieldCurveQueryParams(**params)

    @staticmethod
    async def aextract_data(query: FmpYieldCurveQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        key = require_key(credentials, "fmp")
        end = query.date or date.today()
        body = await http.amake_json_request(url("treasury-rates"), timeout=30,
                                             params={"from": (end - timedelta(days=10)).isoformat(), "to": end.isoformat(), "apikey": key})
        return treasury_curve_rows(check(body))

    @staticmethod
    def transform_data(query: FmpYieldCurveQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[FmpYieldCurveData]:
        return [FmpYieldCurveData.model_validate(d) for d in data]
