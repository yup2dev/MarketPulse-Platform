"""db 종목 스크리너 — 종목 마스터 + 프로필 + 최신 재무지표를 붙여 조건으로 거른다.

    유니버스    MBS_IN_STBD_MST (활성 · 주식)
    규모 · 분류  MBS_IN_STK_PROFILE (없으면 마스터 값)
    재무        MBS_IN_FINANCIAL_METRICS 의 종목별 최신 행 — roe · roa · profit_margin 은 소수(0.32)로 적재돼 % 로 바꾼다

실시간 가격은 없다 — 가격 조건은 부르는 쪽이 시세로 붙인 뒤 건다.
표를 읽어 붙인 뒤 조건으로 거르는 것까지 받아 오기(extract)에서 한다.
"""
from typing import Any, Optional

from pydantic import Field, create_model

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import RANGE_FIELDS, nonzero_float, ratio_to_pct, screener_matches
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_FINANCIAL_METRICS, MBS_IN_STBD_MST, MBS_IN_STK_PROFILE
from MarketPulsePlatform.core.standard_models.equity_screener import EquityScreenerData, EquityScreenerQueryParams

_DbEquityScreenerRanges = create_model(  # type: ignore[call-overload]
    "_DbEquityScreenerRanges",
    __base__=EquityScreenerQueryParams,
    **{f"{f}_{side}": (Optional[float], Field(default=None, description=f"{f} {'이상' if side == 'min' else '이하'}"))
       for f in RANGE_FIELDS for side in ("min", "max")},
)


class DbEquityScreenerQueryParams(_DbEquityScreenerRanges):  # type: ignore[valid-type, misc]
    market: Optional[str] = Field(default=None, description="domestic = 원화 종목, overseas = 그 외 (다른 값은 거르지 않는다)")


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
            })
        rows = [r for r in rows if screener_matches(r, query)]
        return rows[: query.limit] if query.limit else rows

    @staticmethod
    def transform_data(query: DbEquityScreenerQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbEquityScreenerData]:
        return [DbEquityScreenerData.model_validate(d) for d in data]
