"""db 종목 스크리너 — 종목 마스터 + 프로필 + 최신 재무지표 + 기간별 수익률을 붙여 조건으로 거르고 정렬한다.

    유니버스    MBS_IN_STBD_MST (활성 · 주식)
    규모 · 분류  MBS_IN_STK_PROFILE (없으면 마스터 값)
    재무        MBS_IN_FINANCIAL_METRICS 의 종목별 최신 행 — roe · roa · profit_margin 은 소수(0.32)로 적재돼 % 로 바꾼다
    가격 · 수익률  MBS_IN_STK_PERIOD_RTN — 마지막 적재일 종가 · 1일 등락률 · 1주 … 1년 수익률(%) · 거래대금(원 환산)

실시간 가격은 없다 (마지막 적재일 값). 표를 읽어 붙인 뒤 거르고 정렬하는 것까지 받아 오기(extract)에서 한다.
"""
from datetime import date as date_type
from typing import Any, Literal, Optional

from pydantic import Field, create_model

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import (
    RANGE_FIELDS, SCREENER_SORTS, nonzero_float, period_returns, ratio_to_pct, screener_matches, screener_sorted,
)
from MarketPulsePlatform.providers.models.db.utils.schema import (
    MBS_IN_FINANCIAL_METRICS, MBS_IN_STBD_MST, MBS_IN_STK_PERIOD_RTN, MBS_IN_STK_PROFILE,
)
from MarketPulsePlatform.core.standard_models.equity_screener import EquityScreenerData, EquityScreenerQueryParams

_DbEquityScreenerRanges = create_model(  # type: ignore[call-overload]
    "_DbEquityScreenerRanges",
    __base__=EquityScreenerQueryParams,
    **{f"{f}_{side}": (Optional[float], Field(default=None, description=f"{f} {'이상' if side == 'min' else '이하'}"))
       for f in RANGE_FIELDS for side in ("min", "max")},
)


class DbEquityScreenerQueryParams(_DbEquityScreenerRanges):  # type: ignore[valid-type, misc]
    __json_schema_extra__ = {"sort_by": {"choices": SCREENER_SORTS}, "market": {"choices": ["domestic", "overseas"]}}

    market: Optional[str] = Field(default=None, description="domestic = 원화 종목, overseas = 그 외 (다른 값은 거르지 않는다)")
    sort_by: str = Field(default="trade_value", description="정렬 칸 (trade_value 거래대금 · market_cap · change_1d · return_1m …)")
    ascending: bool = Field(default=False, description="오름차순 (기본은 큰 값부터)")


class DbEquityScreenerData(EquityScreenerData):
    currency: Optional[str] = Field(default=None, description="통화")
    beta: Optional[float] = Field(default=None, description="베타")
    pe_ratio: Optional[float] = Field(default=None, description="PER")
    pb_ratio: Optional[float] = Field(default=None, description="PBR")
    roe: Optional[float] = Field(default=None, description="ROE (%)")
    roa: Optional[float] = Field(default=None, description="ROA (%)")
    profit_margin: Optional[float] = Field(default=None, description="순이익률 (%)")
    debt_to_equity: Optional[float] = Field(default=None, description="부채비율 D/E")
    current_ratio: Optional[float] = Field(default=None, description="유동비율")
    quick_ratio: Optional[float] = Field(default=None, description="당좌비율")
    price: Optional[float] = Field(default=None, description="종가 (마지막 적재일, 종목 통화)")
    change_1d: Optional[float] = Field(default=None, description="1일 등락률 (%)")
    return_1w: Optional[float] = Field(default=None, description="1주 수익률 (%)")
    return_1m: Optional[float] = Field(default=None, description="1개월 수익률 (%)")
    return_3m: Optional[float] = Field(default=None, description="3개월 수익률 (%)")
    return_6m: Optional[float] = Field(default=None, description="6개월 수익률 (%)")
    return_1y: Optional[float] = Field(default=None, description="1년 수익률 (%)")
    trade_value: Optional[float] = Field(default=None, description="거래대금 (원 환산)")
    volume: Optional[int] = Field(default=None, description="거래량")
    price_date: Optional[date_type] = Field(default=None, description="가격 기준일")


class DbEquityScreenerFetcher(DbFetcher[DbEquityScreenerQueryParams, list[DbEquityScreenerData]]):
    """DbEquityScreener Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbEquityScreenerQueryParams:
        return DbEquityScreenerQueryParams(**params)

    @staticmethod
    def extract_data(query: DbEquityScreenerQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        masters = db.query(MBS_IN_STBD_MST).filter(MBS_IN_STBD_MST.is_active.is_(True)).all()
        profiles = {p.stk_cd: p for p in db.query(MBS_IN_STK_PROFILE).all()}
        metrics: dict[str, Any] = {}
        m_t = MBS_IN_FINANCIAL_METRICS
        for m in db.query(m_t).order_by(m_t.stk_cd, m_t.base_ymd.desc()):
            metrics.setdefault(m.stk_cd, m)   # 종목별 최신 행
        prices = period_returns(db.query(MBS_IN_STK_PERIOD_RTN).all())
        rows = []
        for b in masters:
            if not b.ticker_cd or (b.asset_type or "stock") != "stock":
                continue
            p, m = profiles.get(b.ticker_cd), metrics.get(b.ticker_cd)
            rows.append({
                "symbol": b.ticker_cd,
                "name": (p.stk_nm if p else b.ticker_nm) or b.ticker_cd,
                "currency": (p.currency if p else b.curr) or "USD",
                "sector": (p.sector if p else b.sector) or "",
                "industry": (p.industry if p else b.industry) or "",
                "exchange": (p.exchange if p else b.exchange) or "",
                "market_cap": nonzero_float(p.market_cap) if p else None,
                "beta": nonzero_float(p.beta) if p else None,
                "pe_ratio": nonzero_float(m.pe_ratio) if m else None,
                "pb_ratio": nonzero_float(m.pb_ratio) if m else None,
                "roe": ratio_to_pct(m.roe) if m else None,
                "roa": ratio_to_pct(m.roa) if m else None,
                "profit_margin": ratio_to_pct(m.profit_margin) if m else None,
                "debt_to_equity": nonzero_float(m.debt_to_equity) if m else None,
                "current_ratio": nonzero_float(m.current_ratio) if m else None,
                "quick_ratio": nonzero_float(m.quick_ratio) if m else None,
                **prices.get(b.ticker_cd, {}),
            })
        rows = [r for r in rows if screener_matches(r, query)]
        rows = screener_sorted(rows, query.sort_by if query.sort_by in SCREENER_SORTS else "trade_value", query.ascending)
        return rows[: query.limit] if query.limit else rows

    @staticmethod
    def transform_data(query: DbEquityScreenerQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbEquityScreenerData]:
        return [DbEquityScreenerData.model_validate(d) for d in data]
