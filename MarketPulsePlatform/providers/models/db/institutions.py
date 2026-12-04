"""db 기관 13F — 목록 · 포트폴리오 · 전 기관 요약 · 추정 수익률. 모두 로컬 배치(Institutional13FCollector)가 적재한 것만 읽는다.

    InstitutionsList        MBS_IN_INSTI_MST
    InstitutionalHoldings   MBS_IN_INSTI_PORT + HOLD (period 를 주면 *_HIST)
    InstitutionsSummary     MBS_IN_INSTI_PORT (period 를 주면 PORT_HIST) — 보유 종목(기관당 수천 행)은 읽지 않는다
    FundPerformance         MBS_IN_INSTI_PERF

13F 원본 파싱은 서버에서 하지 않는다 — 적재 전이면 빈 결과.
포트폴리오 · 요약 행에는 available_periods(적재된 분기, 최신순)를 실어 위젯이 분기 선택지를 만든다.
"""
from typing import Any, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import DbFetcher
from MarketPulsePlatform.providers.models.db.utils.helpers import holding_periods
from MarketPulsePlatform.providers.models.db.utils.schema import (
    MBS_IN_INSTI_HOLD, MBS_IN_INSTI_HOLD_HIST, MBS_IN_INSTI_MST, MBS_IN_INSTI_PERF, MBS_IN_INSTI_PORT, MBS_IN_INSTI_PORT_HIST,
)
from MarketPulsePlatform.core.standard_models.institution_fund_performance import FundPerformanceData, FundPerformanceQueryParams
from MarketPulsePlatform.core.standard_models.institution_holdings import (
    HoldingData, InstitutionalHoldingsData, InstitutionalHoldingsQueryParams,
)
from MarketPulsePlatform.core.standard_models.institution_list import InstitutionInfo, InstitutionsListQueryParams
from MarketPulsePlatform.core.standard_models.institution_summary import InstitutionsSummaryData, InstitutionsSummaryQueryParams

PORT_FIELDS = (
    "id", "institution_key", "manager", "name", "description",
    "total_value", "num_holdings", "filing_date", "period_end", "category",
    "previous_filing_date", "previous_value", "value_change", "value_change_pct",
    "num_new_positions", "num_sold_out", "num_increased", "num_decreased",
    "turnover", "performance", "top_sectors",
)
HOLD_FIELDS = (
    "symbol", "name", "cusip", "value", "shares", "weight",
    "prev_shares", "prev_value", "share_change", "share_change_pct",
    "value_change", "value_change_pct", "status",
)
PERF_FIELDS = tuple(c.name for c in MBS_IN_INSTI_PERF.__table__.columns if c.name != "id")


# ── 목록 ───────────────────────────────────────────────
class DbInstitutionsListQueryParams(InstitutionsListQueryParams):
    loaded_only: bool = Field(default=False, description="포트폴리오가 적재된 기관만 (13F 위젯 선택지)")
    with_performance: bool = Field(default=False, description="추정 수익률이 적재된 기관만 (Fund Performance 위젯 선택지)")


class DbInstitutionInfo(InstitutionInfo):
    pass


class DbInstitutionsListFetcher(DbFetcher[DbInstitutionsListQueryParams, list[DbInstitutionInfo]]):
    """DbInstitutionsList Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbInstitutionsListQueryParams:
        return DbInstitutionsListQueryParams(**params)

    @staticmethod
    def extract_data(query: DbInstitutionsListQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_INSTI_MST
        q = db.query(t).filter(t.is_active.is_(True))
        if query.loaded_only:
            q = q.filter(t.institution_key.in_(db.query(MBS_IN_INSTI_PORT.institution_key)))
        if query.with_performance:
            q = q.filter(t.institution_key.in_(db.query(MBS_IN_INSTI_PERF.institution_key)))
        return [
            {"key": r.institution_key, "name": r.name, "manager": r.manager, "cik": r.cik, "description": r.description}
            for r in q.order_by(t.name).limit(query.limit).all()
        ]

    @staticmethod
    def transform_data(query: DbInstitutionsListQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbInstitutionInfo]:
        return [DbInstitutionInfo.model_validate(d) for d in data]


# ── 포트폴리오 ──────────────────────────────────────────
class DbInstitutionalHoldingsQueryParams(InstitutionalHoldingsQueryParams):
    pass


class DbInstitutionalHoldingsData(InstitutionalHoldingsData):
    stocks: list[HoldingData] = Field(default_factory=list, description="보유 종목 (비중 순)")
    sold_positions: list[HoldingData] = Field(default_factory=list, description="이번 분기에 판 종목")


class DbInstitutionalHoldingsFetcher(DbFetcher[DbInstitutionalHoldingsQueryParams, list[DbInstitutionalHoldingsData]]):
    """DbInstitutionalHoldings Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbInstitutionalHoldingsQueryParams:
        return DbInstitutionalHoldingsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbInstitutionalHoldingsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        key = query.institution_key
        if query.period:
            port = db.get(MBS_IN_INSTI_PORT_HIST, (key, query.period))
            hold, extra_filter = MBS_IN_INSTI_HOLD_HIST, [MBS_IN_INSTI_HOLD_HIST.period == query.period]
        else:
            port = db.get(MBS_IN_INSTI_PORT, key)
            hold, extra_filter = MBS_IN_INSTI_HOLD, []
        if port is None:
            return []   # 적재 전 (기관 또는 그 분기)
        summary = {f: getattr(port, f, None) for f in PORT_FIELDS}
        if query.period:
            summary["period_end"] = query.period
        summary["available_periods"] = holding_periods(db, key).get(key, [])
        summary["stocks"], summary["sold_positions"] = [], []
        if query.summary_only:   # 요약만 — 보유 종목은 읽지 않는다
            return [summary]
        for r in db.query(hold).filter(hold.institution_key == key, *extra_filter).order_by(hold.is_sold, hold.seq).all():
            (summary["sold_positions"] if r.is_sold else summary["stocks"]).append({f: getattr(r, f, None) for f in HOLD_FIELDS})
        return [summary]

    @staticmethod
    def transform_data(query: DbInstitutionalHoldingsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbInstitutionalHoldingsData]:
        return [DbInstitutionalHoldingsData.model_validate(d) for d in data]


# ── 전 기관 요약 ────────────────────────────────────────
class DbInstitutionsSummaryQueryParams(InstitutionsSummaryQueryParams):
    pass


class DbInstitutionsSummaryData(InstitutionsSummaryData):
    stocks: list[HoldingData] = Field(default_factory=list, description="요약에서는 비어 있다")
    sold_positions: list[HoldingData] = Field(default_factory=list, description="요약에서는 비어 있다")


class DbInstitutionsSummaryFetcher(DbFetcher[DbInstitutionsSummaryQueryParams, list[DbInstitutionsSummaryData]]):
    """DbInstitutionsSummary Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbInstitutionsSummaryQueryParams:
        return DbInstitutionsSummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: DbInstitutionsSummaryQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        periods = holding_periods(db)
        port = MBS_IN_INSTI_PORT_HIST if query.period else MBS_IN_INSTI_PORT
        q = (
            db.query(port)
            .join(MBS_IN_INSTI_MST, MBS_IN_INSTI_MST.institution_key == port.institution_key)
            .filter(MBS_IN_INSTI_MST.is_active.is_(True))
        )
        if query.period:
            q = q.filter(MBS_IN_INSTI_PORT_HIST.period == query.period)
        out = []
        for row in q.all():
            summary = {f: getattr(row, f, None) for f in PORT_FIELDS}
            if query.period:
                summary["period_end"] = query.period
            summary["available_periods"] = periods.get(row.institution_key, [])
            summary["stocks"], summary["sold_positions"] = [], []
            out.append(summary)
        return out

    @staticmethod
    def transform_data(query: DbInstitutionsSummaryQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbInstitutionsSummaryData]:
        return [DbInstitutionsSummaryData.model_validate(d) for d in data]


# ── 추정 수익률 ─────────────────────────────────────────
class DbFundPerformanceQueryParams(FundPerformanceQueryParams):
    pass


class DbFundPerformanceData(FundPerformanceData):
    pass


class DbFundPerformanceFetcher(DbFetcher[DbFundPerformanceQueryParams, list[DbFundPerformanceData]]):
    """최신 분기 먼저. cumulative_return_pct 는 적재 구간 기준이다 — 조회 구간 누적이 필요하면 command 가 다시 계산한다."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbFundPerformanceQueryParams:
        return DbFundPerformanceQueryParams(**params)

    @staticmethod
    def extract_data(query: DbFundPerformanceQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        t = MBS_IN_INSTI_PERF
        rows = (
            db.query(t)
            .filter(t.institution_key == query.institution_key)
            .order_by(t.period.desc())
            .limit(max(1, query.quarters - 1))   # quarters 개 스냅샷의 분기쌍 비교 → 행은 quarters - 1 개
            .all()
        )
        return [{f: getattr(r, f) for f in PERF_FIELDS} for r in rows]

    @staticmethod
    def transform_data(query: DbFundPerformanceQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbFundPerformanceData]:
        return [DbFundPerformanceData.model_validate(d) for d in data]
