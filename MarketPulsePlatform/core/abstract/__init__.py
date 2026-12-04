"""추상 — provider 가 상속하는 베이스 클래스. 실행(core.query)은 모른다.

    models.py         QueryParams    조회 파라미터 (__alias_dict__: 표준 이름 → 소스 이름, __json_schema_extra__: 화면 힌트)
                      Data           결과 행 (__alias_dict__: 표준 이름 → 소스 키)
    fetcher.py        Fetcher        조회 한 번 = 쿼리 → 받아 오기(target) → 계산 → 행
                      Target         받아 오기가 도는 곳 — server · local · db
    base_fetchers.py  ApiFetcher · LibraryFetcher · ComputeFetcher · LocalFetcher · DbFetcher
    result.py         MetaResult     행 + 표 전체 정보(metadata)
    process.py        ProcessData    가공용 Data — 원본 표준 모델 행에서 칸마다 함수로 (__source__ · __calc_dict__)
    provider.py       Provider       데이터 소스 하나 = 이름 · 키 · 캐시 기본값 · {모델 이름: Fetcher}
"""
from MarketPulsePlatform.core.abstract.base_fetchers import (
    ApiFetcher, ComputeFetcher, DbFetcher, LibraryFetcher, LocalFetcher,
)
from MarketPulsePlatform.core.abstract.fetcher import ExtractMode, Fetcher, Target
from MarketPulsePlatform.core.abstract.models import Data, QueryParams
from MarketPulsePlatform.core.abstract.process import ProcessData
from MarketPulsePlatform.core.abstract.provider import Provider
from MarketPulsePlatform.core.abstract.result import MetaResult

__all__ = [
    "ApiFetcher", "ComputeFetcher", "Data", "DbFetcher", "ExtractMode", "Fetcher", "LibraryFetcher", "LocalFetcher", "MetaResult",
    "ProcessData", "Provider", "QueryParams", "Target",
]
