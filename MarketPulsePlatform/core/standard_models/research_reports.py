"""표준 모델 ResearchReports — 리서치 보고서 목록 (본문은 앞부분만)."""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class ResearchReportsQueryParams(QueryParams):
    """리서치 보고서"""

    __json_schema_extra__ = {"report_type": {"choices": ["analyst", "estimates", "annual"]}}

    symbol: Optional[str] = Field(default=None, description="대상 종목 (없으면 전체)")
    report_type: Optional[str] = Field(default=None, description="보고서 유형 (없으면 전체)")
    limit: int = Field(default=100, ge=1, description="최대 보고서 수")


class ResearchReportsData(Data):
    report_id: str = Field(description="보고서 식별자")
    symbol: Optional[str] = Field(default=None, description="대상 종목")
    title: str = Field(description="보고서 제목")
    report_type: str = Field(description="analyst · estimates · annual")
    source: Optional[str] = Field(default=None, description="증권사 · 작성기관")
    published_date: Optional[date_type] = Field(default=None, description="발행일")
    file_name: Optional[str] = Field(default=None, description="원본 파일명")
    file_size: Optional[int] = Field(default=None, description="파일 크기 (bytes)")
    num_pages: Optional[int] = Field(default=None, description="페이지 수")
    excerpt: Optional[str] = Field(default=None, description="본문 첫 부분")
    created_at: Optional[str] = Field(default=None, description="적재 시각")
