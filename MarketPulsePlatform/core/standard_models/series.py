"""표준 모델 Series — 경제 · 산업 통계 시계열 (금리 · 물가 · 지수 · 생산 …).

행 하나 = 날짜 하나 × 계열 하나 (세로형). symbol="A,B" 면 A 의 행들 · B 의 행들이 한 목록에 온다.

symbol 표기 — 계열을 가리키는 코드를 '/' 로 잇는다. 쉼표로 여러 계열. 응답 행의 symbol 도 같은 표기다.
    fred    DGS10                                   계열 ID
    ecos    722Y001/0101000                         통계표/항목1[/항목2/항목3]
    kosis   101/DT_1J22003/T/0                      기관/통계표[/항목[/분류1[/분류2]]] (빠진 코드 = 전부)
    cftc    088691/net                              계약 코드/net(순포지션) · oi(미결제약정)
    portwatch  HORMUZ/tanker                        통로[/tanker · container]
    finra · ofr · nyfed · treasury · defillama      정해진 코드 — 모델의 선택지에 있다 (MARGIN_DEBT · FSI · SOFR · TGA · USD)
    finmind 2330                                    대만 종목 번호
주기(빈도) 같은 소스 고유 파라미터는 provider QueryParams 에 있다.
"""
from datetime import date as date_type
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class SeriesQueryParams(QueryParams):
    """경제 · 산업 통계 시계열"""

    __json_schema_extra__ = {"symbol": {"multiple_items_allowed": True}}

    symbol: str = Field(description="계열 코드 (쉼표로 여러 개) — fred DGS10 · ecos 722Y001/0101000 · kosis 101/DT_1J22003/T/0")
    start_date: Optional[date_type] = Field(default=None, description="시작일 (YYYY-MM-DD)")
    end_date: Optional[date_type] = Field(default=None, description="종료일 (YYYY-MM-DD)")


class SeriesData(Data):
    """계열 하나의 관측치 하나."""

    date: date_type = Field(description="관측일 (월 · 분기 · 연 통계는 기간 첫날)")
    symbol: str = Field(description="계열 코드 — 요청의 symbol 표기")
    value: Optional[float] = Field(default=None, description="값 (통계부호 · 빈 값은 None)")
    name: Optional[str] = Field(default=None, description="계열 이름")
    unit: Optional[str] = Field(default=None, description="단위")
