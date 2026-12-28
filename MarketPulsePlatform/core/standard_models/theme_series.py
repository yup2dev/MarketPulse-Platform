"""표준 모델 ThemeSeries — 여러 회사 · 통계를 묶어 이야기 하나로 만든 시계열 (하이퍼스케일러 설비투자 · 이자 대 국방비 …).

행 하나 = 기간 하나 × 계열 하나 (세로형). 표 전체 정보는 metadata:
    headline · subline   값에서 뽑은 헤드라인 · 근거 한 줄 (core/common/headlines)
    note                 계산 방법 · 범위
    as_of                마지막 실적 기간 (2026Q3)
    refs                 기준선 [{y, label}] — y 는 value 와 같은 단위
"""
from datetime import date as date_type

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class ThemeSeriesQueryParams(QueryParams):
    """여러 회사 · 통계를 묶은 테마 시계열"""

    theme: str = Field(description="테마")


class ThemeSeriesData(Data):
    """계열 하나의 기간 하나."""

    date: date_type = Field(description="기간 첫날")
    period: str = Field(description="기간 (연간 2026 · 분기 2026Q3)")
    symbol: str = Field(description="계열 코드 (종목 · 통계 계열 · 합계 TOTAL · 추정 EST)")
    name: str = Field(description="계열 이름")
    value: float = Field(description="값")
    unit: str = Field(description="단위 (USD · %)")
    estimate: bool = Field(default=False, description="실적이 아니라 추정한 값인지")
