"""BLS 계열 검색 — BLS 에 계열 검색 API 가 없어 조사(survey) 목록을 이름으로 거른다.

결과의 symbol 은 조사 코드(계열 ID 앞 두 글자 — 예: CU 소비자물가 · LN 노동력 · CE 고용).
공식 문서: https://www.bls.gov/developers/api_signature_v2.htm#surveys
"""
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.standard_models.series_search import SeriesSearchData, SeriesSearchQueryParams
from MarketPulsePlatform.providers.models.bls.utils.helpers import SURVEYS_URL, survey_rows


class BlsSeriesSearchQueryParams(SeriesSearchQueryParams):
    """BLS Series Search Query."""


class BlsSeriesSearchData(SeriesSearchData):
    """BLS Series Search Data — symbol = 조사 코드."""


class BlsSeriesSearchFetcher(ApiFetcher[BlsSeriesSearchQueryParams, list[BlsSeriesSearchData]]):
    """BLS Series Search Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> BlsSeriesSearchQueryParams:
        return BlsSeriesSearchQueryParams(**params)

    @staticmethod
    async def aextract_data(query: BlsSeriesSearchQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        return survey_rows(await http.amake_json_request(SURVEYS_URL, timeout=30), query.query)

    @staticmethod
    def transform_data(query: BlsSeriesSearchQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[BlsSeriesSearchData]:
        return [BlsSeriesSearchData.model_validate(d) for d in data]
