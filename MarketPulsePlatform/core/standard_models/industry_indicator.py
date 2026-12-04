"""산업 지표 공통 꼴 — 산업 통계 표준 모델(광공업 생산 · 가동률 · 수출입 …)이 상속한다. 이것을 직접 구현하는 provider 는 없다.

어느 소스가 주든 지표 한 칸은 이 칸들을 갖는다: 날짜 · 고른 분류(category) · 값 · 단위 · 증감률.
소스 고유 칸(KOSIS 항목 · 분류 코드 · 수록주기 …)은 provider 모델에 둔다.
"""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class IndicatorQueryParams(QueryParams):
    """산업 지표"""

    category: str = Field(description="분류 키 (쉼표로 여러 개, all = 전부) — 선택지는 provider 가 정한다")
    start_date: Optional[date_type] = Field(default=None, description="시작일")
    end_date: Optional[date_type] = Field(default=None, description="종료일")


class IndicatorData(Data):
    date: date_type = Field(description="기간 시작일")
    category: str = Field(description="분류 키")
    value: Optional[float] = Field(default=None, description="값")
    unit: Optional[str] = Field(default=None, description="단위")
    yoy: Optional[float] = Field(default=None, description="전년 같은 기간 대비 증감률 (%)")
    mom: Optional[float] = Field(default=None, description="직전 기간 대비 증감률 (%)")
