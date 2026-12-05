"""Yahoo 가격 이력 — yfinance 공식 문서 기준.

https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.history.html
  Ticker(symbol).history(period | start, end, interval, auto_adjust, actions) → DataFrame
  index: Date (일 · 주 · 월봉) · Datetime (분봉, 거래소 시각), 열: Open · High · Low · Close · Volume
  분봉은 Yahoo 가 최근 것만 준다 (1m 7일 · 그 밖의 분봉 60일)

단계 — 어디서 도는가
  [exe]  transform_query → extract_data   yfinance 호출 → 시각순 행 + 전 봉 대비 change · change_percent (JSON — yfinance 는 exe 에만 있다)
  [서버] transform_data                    YahooEquityHistoricalData 로 검증
기간: period(1d · 5d · 6mo …)를 주면 Yahoo 에 그대로 넘긴다 — 장이 닫힌 날에도 마지막 거래일까지 온다.
      start_date · end_date 를 주면 그 범위 (end_date 그날 포함).
"""
from datetime import timedelta
from typing import Any, Literal, Optional

from pydantic import Field, field_validator

from MarketPulsePlatform.core.abstract import LocalFetcher
from MarketPulsePlatform.providers.models.yahoo.utils.helpers import INTRADAY, parse_period, to_row, with_change
from MarketPulsePlatform.core.standard_models.equity_historical import EquityHistoricalData, EquityHistoricalQueryParams

#: 기간 · 시작 · 종료일이 모두 없을 때 받아 올 기간
DEFAULT_PERIOD = "1y"


class YahooEquityHistoricalQueryParams(EquityHistoricalQueryParams):
    """Yahoo Price History Query."""

    __json_schema_extra__ = {"interval": {"choices": ["1m", "5m", "15m", "30m", "1h", "1d", "1wk", "1mo"]}}

    interval: Literal["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"] = Field(
        default="1d", description="봉 간격 — 분봉(1m · 5m · 15m …)은 최근 것만 (1m 7일 · 그 밖 60일)")
    period: Optional[str] = Field(default=None, description="기간 (1d · 5d · 1mo · 6mo · 1y · ytd · max) — 시작 · 종료일 대신")
    adjusted: bool = Field(default=True, description="배당 · 분할을 반영한 수정 주가")

    @field_validator("period")
    @classmethod
    def _period(cls, v: Optional[str]) -> Optional[str]:
        return parse_period(v)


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
            options["end"] = (query.end_date + timedelta(days=1)).isoformat()   # yfinance 의 end 는 그날을 빼므로 하루 뒤
        if not (query.start_date or query.end_date):
            options["period"] = query.period or DEFAULT_PERIOD
        frame = yf.Ticker(query.symbol).history(**options)
        if frame is None or frame.empty:
            return []
        intraday = query.interval in INTRADAY
        return with_change([to_row(record, intraday) for record in frame.reset_index().to_dict("records")])

    @staticmethod
    def transform_data(query: YahooEquityHistoricalQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[YahooEquityHistoricalData]:
        return [YahooEquityHistoricalData.model_validate(d) for d in data]
