"""Yahoo 가격 이력 — yfinance 공식 문서 기준.

https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.history.html
  Ticker(symbol).history(period | start, end, interval, auto_adjust, actions) → DataFrame
  index: Date (일 · 주 · 월봉), 열: Open · High · Low · Close · Volume

단계 — 어디서 도는가
  [exe]  transform_query → extract_data   yfinance 호출 → 날짜순 행 + 전 봉 대비 change · change_percent (JSON — yfinance 는 exe 에만 있다)
  [서버] transform_data                    YahooEquityHistoricalData 로 검증
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import to_row, with_change
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData, EquityHistoricalQueryParams

#: 시작 · 종료일이 둘 다 없을 때 받아 올 기간
DEFAULT_PERIOD = "1y"


class YahooEquityHistoricalQueryParams(EquityHistoricalQueryParams):
    """Yahoo Price History Query."""

    __json_schema_extra__ = {"interval": {"choices": ["1d", "1wk", "1mo"]}}

    adjusted: bool = Field(default=True, description="배당 · 분할을 반영한 수정 주가")


class YahooEquityHistoricalData(EquityHistoricalData):
    """Yahoo Price History Data."""

    change: Optional[float] = Field(default=None, description="직전 유효 종가 대비 변화")
    change_percent: Optional[float] = Field(default=None, description="직전 유효 종가 대비 변화율 (%)")


class YahooEquityHistoricalFetcher(LocalFetcher[YahooEquityHistoricalQueryParams, list[YahooEquityHistoricalData]]):
    """Yahoo Price History Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> YahooEquityHistoricalQueryParams:
        return YahooEquityHistoricalQueryParams(**params)

    @staticmethod
    def extract_data(query: YahooEquityHistoricalQueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        import yfinance as yf  # exe 에만 있다 — 서버는 이 모듈 없이 뜬다

        options: dict[str, Any] = {"interval": query.interval, "auto_adjust": query.adjusted, "actions": False}
        if query.start_date:
            options["start"] = query.start_date.isoformat()
        if query.end_date:
            options["end"] = query.end_date.isoformat()
        if not (query.start_date or query.end_date):
            options["period"] = DEFAULT_PERIOD
        frame = yf.Ticker(query.symbol).history(**options)
        if frame is None or frame.empty:
            return []
        return with_change([to_row(record) for record in frame.reset_index().to_dict("records")])

    @staticmethod
    def transform_data(query: YahooEquityHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityHistoricalData]:
        return [YahooEquityHistoricalData.model_validate(d) for d in data]
