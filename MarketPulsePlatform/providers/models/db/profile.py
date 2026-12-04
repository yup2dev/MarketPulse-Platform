"""db 회사 개요 — 배치가 적재한 종목 프로필(MBS_IN_STK_PROFILE). symbol 은 쉼표로 여러 개."""
from datetime import date as date_type
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import codes, profile_row
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STK_PROFILE
from MarketPulsePlatform.core.standard_models.equity_info import EquityInfoData, EquityInfoQueryParams


class DbEquityInfoQueryParams(EquityInfoQueryParams):
    pass


class DbEquityInfoData(EquityInfoData):
    currency: Optional[str] = Field(default=None, description="통화")
    market_cap: Optional[float] = Field(default=None, description="시가총액")
    beta: Optional[float] = Field(default=None, description="베타")
    price: Optional[float] = Field(default=None, description="가격")
    image: Optional[str] = Field(default=None, description="로고 이미지 URL")
    ipo_date: Optional[date_type] = Field(default=None, description="상장일")
    in_sp500: Optional[bool] = Field(default=None, description="S&P 500 편입")
    in_nasdaq100: Optional[bool] = Field(default=None, description="나스닥 100 편입")
    in_dow30: Optional[bool] = Field(default=None, description="다우 30 편입")


class DbEquityInfoFetcher(DbFetcher[DbEquityInfoQueryParams, list[DbEquityInfoData]]):
    """DbEquityInfo Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbEquityInfoQueryParams:
        return DbEquityInfoQueryParams(**params)

    @staticmethod
    def extract_data(query: DbEquityInfoQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        wanted = codes(query.symbol)
        if not wanted:
            return []
        return [profile_row(r) for r in db.query(MBS_IN_STK_PROFILE).filter(MBS_IN_STK_PROFILE.stk_cd.in_(wanted)).all()]

    @staticmethod
    def transform_data(query: DbEquityInfoQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbEquityInfoData]:
        return [DbEquityInfoData.model_validate(d) for d in data]
