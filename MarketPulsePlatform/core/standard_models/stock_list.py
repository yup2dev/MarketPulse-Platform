"""표준 모델 StockList — 거래소 · 시장 단위 종목 유니버스 (1행 = 1종목)."""
from typing import Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class StockListQueryParams(QueryParams):
    """종목 목록"""

    __json_schema_extra__ = {"asset_class": {"choices": ["stock", "etf"]}}

    market: Optional[str] = Field(default=None, description="시장 · 거래소 코드 (KOSPI, KOSDAQ, NYSE, NASDAQ …)")
    asset_class: str = Field(default="stock", description="자산 유형 (stock · etf)")
    active_only: bool = Field(default=True, description="활성 종목만")


class StockListData(Data):
    ticker_cd: str = Field(description="종목 코드")
    ticker_nm: str = Field(description="종목명")
    asset_type: str = Field(default="stock", description="자산 유형")
    exchange: Optional[str] = Field(default=None, description="상장 거래소")
    country: Optional[str] = Field(default=None, description="국가")
    curr: Optional[str] = Field(default=None, description="통화")
    sector: Optional[str] = Field(default=None, description="섹터")
    is_active: bool = Field(default=True, description="활성 여부")
