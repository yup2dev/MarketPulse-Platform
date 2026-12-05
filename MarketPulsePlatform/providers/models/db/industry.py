"""db 산업 화면 — 운영 DB 의 산업 카탈로그(industries · industry_datasets · industry_dataset_series · industry_sectors).

  IndustryList        산업 목록 (데이터셋 수 · NEW 표시)
  IndustryDatasets    산업의 데이터셋 (+계열)
  IndustrySeries      데이터셋의 계열 — 차트 머리줄의 선택지
  IndustryData        데이터셋 + 계열의 시계열 — 카탈로그가 가리키는 등록 모델(kosis …)을 run_model 로 부른다
  IndustrySummary     같은 시계열의 요약 카드
  IndustryCompanies   산업 업종에 속한 종목 + 종목마다 가장 최근 일봉 (종목 마스터 · 일봉 적재 기준)
카탈로그는 DB 행이다 — 데이터셋의 model 칸은 등록 모델 이름 그대로 (KosisProductTrade …).
"""
from datetime import date as date_type
from typing import Any, Literal, Optional

from pydantic import Field
from sqlalchemy import func

from MarketPulsePlatform.core.abstract import Data, DbFetcher, MetaResult, QueryParams
from MarketPulsePlatform.providers.models.db.utils.helpers import (
    INDUSTRY_PERIODS, industry_cards, industry_dataset_rows, months_since, query_string, to_float,
)
from MarketPulsePlatform.providers.models.db.utils.schema import (
    INDUSTRIES, INDUSTRY_DATASET_SERIES, INDUSTRY_DATASETS, INDUSTRY_SECTORS, MBS_IN_STBD_MST, MBS_IN_STK_STBD,
)


# ── IndustryList ──
class DbIndustryListQueryParams(QueryParams):
    """Industry List Query."""


class DbIndustryListData(Data):
    """산업 한 줄."""

    industry: str = Field(description="산업 코드 (예: semiconductor)")
    name: str = Field(description="산업 이름")
    is_new: bool = Field(default=False, description="목록에 NEW 표시")
    dataset_count: int = Field(default=0, description="데이터셋 수 — 0 이면 준비 중")


class DbIndustryListFetcher(DbFetcher[DbIndustryListQueryParams, list[DbIndustryListData]]):
    """사용 중인 산업 — 정렬 순서대로, 데이터셋 수 포함."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustryListQueryParams:
        return DbIndustryListQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustryListQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        counts = dict(db.query(INDUSTRY_DATASETS.industry_code, func.count())
                      .filter(INDUSTRY_DATASETS.use_yn == "Y").group_by(INDUSTRY_DATASETS.industry_code).all())
        rows = (db.query(INDUSTRIES).filter(INDUSTRIES.use_yn == "Y")
                .order_by(INDUSTRIES.sort_seq, INDUSTRIES.industry_code).all())
        return [{"industry": r.industry_code, "name": r.name, "is_new": r.new_yn == "Y",
                 "dataset_count": counts.get(r.industry_code, 0)} for r in rows]

    @staticmethod
    def transform_data(query: DbIndustryListQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbIndustryListData]:
        return [DbIndustryListData.model_validate(d) for d in data]


# ── IndustryDatasets ──
class DbIndustryDatasetsQueryParams(QueryParams):
    """Industry Datasets Query."""

    industry: Optional[str] = Field(default=None, max_length=30, description="산업 코드 — 비우면 전부")


class DbIndustryDatasetsData(Data):
    """데이터셋 한 줄 — /api/data/{provider}/{model} 로 부르는 통계 하나."""

    dataset: str = Field(description="데이터셋 ID (예: semi-exports)")
    industry: str = Field(description="산업 코드")
    group: Optional[str] = Field(default=None, description="목록 안의 묶음 (수출 · 생산)")
    name: str = Field(description="데이터셋 이름")
    provider: str = Field(description="데이터를 주는 provider")
    model: str = Field(description="등록 모델 이름")
    params: dict[str, str] = Field(default_factory=dict, description="모든 계열에 붙는 파라미터")
    series: list[dict[str, Any]] = Field(default_factory=list, description="계열 [{code, label, params}]")
    frequency: str = Field(default="M", description="M 월 · Q 분기 · Y 연")
    unit: Optional[str] = Field(default=None, description="단위")
    source: Optional[str] = Field(default=None, description="출처 기관")
    note: Optional[str] = Field(default=None, description="비고")


class DbIndustryDatasetsFetcher(DbFetcher[DbIndustryDatasetsQueryParams, list[DbIndustryDatasetsData]]):
    """사용 중인 데이터셋(+계열). industry 를 주면 그 산업만."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustryDatasetsQueryParams:
        return DbIndustryDatasetsQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustryDatasetsQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        q = (db.query(INDUSTRY_DATASETS).join(INDUSTRIES, INDUSTRIES.industry_code == INDUSTRY_DATASETS.industry_code)
             .filter(INDUSTRY_DATASETS.use_yn == "Y", INDUSTRIES.use_yn == "Y"))
        if query.industry:
            q = q.filter(INDUSTRY_DATASETS.industry_code == query.industry)
        datasets = q.order_by(INDUSTRIES.sort_seq, INDUSTRY_DATASETS.sort_seq, INDUSTRY_DATASETS.dataset_id).all()
        series: dict[str, list[dict[str, Any]]] = {}
        ids = [d.dataset_id for d in datasets]
        if ids:
            for s in (db.query(INDUSTRY_DATASET_SERIES).filter(INDUSTRY_DATASET_SERIES.dataset_id.in_(ids))
                      .order_by(INDUSTRY_DATASET_SERIES.dataset_id, INDUSTRY_DATASET_SERIES.series_seq).all()):
                series.setdefault(s.dataset_id, []).append(
                    {"code": s.series_code, "label": s.label, "params": query_string(s.series_params)})
        return [{"dataset": d.dataset_id, "industry": d.industry_code, "group": d.group_name, "name": d.name,
                 "provider": d.provider, "model": d.model, "params": query_string(d.params),
                 "series": series.get(d.dataset_id, []), "frequency": d.frequency, "unit": d.unit,
                 "source": d.source, "note": d.note} for d in datasets]

    @staticmethod
    def transform_data(query: DbIndustryDatasetsQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbIndustryDatasetsData]:
        return [DbIndustryDatasetsData.model_validate(d) for d in data]


# ── IndustrySeries ──
class DbIndustrySeriesQueryParams(QueryParams):
    """Industry Series Query."""

    dataset: str = Field(max_length=50, description="데이터셋 ID")


class DbIndustrySeriesData(Data):
    """계열 하나 — 차트 머리줄의 선택지."""

    code: str = Field(description="계열 코드 (예: dram)")
    label: str = Field(description="칩에 보일 이름")
    params: dict[str, str] = Field(default_factory=dict, description="이 계열을 부를 때 덧붙일 파라미터")


class DbIndustrySeriesFetcher(DbFetcher[DbIndustrySeriesQueryParams, list[DbIndustrySeriesData]]):
    """데이터셋의 계열."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustrySeriesQueryParams:
        return DbIndustrySeriesQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustrySeriesQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        rows = (db.query(INDUSTRY_DATASET_SERIES).filter(INDUSTRY_DATASET_SERIES.dataset_id == query.dataset)
                .order_by(INDUSTRY_DATASET_SERIES.series_seq).all())
        return [{"code": s.series_code, "label": s.label, "params": query_string(s.series_params)} for s in rows]

    @staticmethod
    def transform_data(query: DbIndustrySeriesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbIndustrySeriesData]:
        return [DbIndustrySeriesData.model_validate(d) for d in data]


# ── IndustryData ──
class DbIndustryDataQueryParams(QueryParams):
    """Industry Data Query."""

    __json_schema_extra__ = {"period": {"choices": list(INDUSTRY_PERIODS)}}

    dataset: str = Field(max_length=50, description="데이터셋 ID")
    series: Optional[str] = Field(default=None, max_length=50, description="계열 코드 — 비우거나 모르면 첫 계열")
    period: Literal["1y", "3y", "5y", "10y", "max"] = Field(default="5y", description="기간 — 마지막 시점에서")
    rate: Literal["yoy", "mom", "none"] = Field(default="yoy", description="rate 칸에 넣을 증감률")
    order: Literal["asc", "desc"] = Field(default="asc", description="날짜 순서")
    limit: Optional[int] = Field(default=None, ge=1, le=600, description="앞에서 몇 개")


class DbIndustryDataData(Data):
    """데이터셋 한 시점."""

    date: date_type = Field(description="시점 (기간 첫날)")
    series: str = Field(description="실제로 그린 계열 코드 — 모르는 계열을 주면 첫 계열")
    value: Optional[float] = Field(default=None, description="값 (단위는 metadata.unit)")
    rate: Optional[float] = Field(default=None, description="고른 증감률 (%) — rate=none 이면 비움")
    yoy: Optional[float] = Field(default=None, description="전년 같은 기간 대비 (%)")
    mom: Optional[float] = Field(default=None, description="직전 기간 대비 (%)")


class DbIndustryDataFetcher(DbFetcher[DbIndustryDataQueryParams, list[DbIndustryDataData]]):
    """차트 · 표가 그대로 그리는 행 — 기간만큼, rate 칸 = 고른 증감률 (metadata 에 이름 · 단위 · 출처)."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustryDataQueryParams:
        return DbIndustryDataQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustryDataQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        rows, meta = industry_dataset_rows(db, kwargs["run_model"], query.dataset, query.series)
        rows = [{**r, "series": meta["series"], "rate": None if query.rate == "none" else r.get(query.rate)}
                for r in months_since(rows, INDUSTRY_PERIODS[query.period])]
        if query.order == "desc":
            rows.reverse()
        return {"rows": rows[: query.limit] if query.limit else rows,
                "metadata": {**meta, "period": query.period, "rate": query.rate}}

    @staticmethod
    def transform_data(query: DbIndustryDataQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[DbIndustryDataData]]:
        return MetaResult(result=[DbIndustryDataData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── IndustrySummary ──
class DbIndustrySummaryQueryParams(QueryParams):
    """Industry Summary Query."""

    dataset: str = Field(max_length=50, description="데이터셋 ID")
    series: Optional[str] = Field(default=None, max_length=50, description="계열 코드 — 비우거나 모르면 첫 계열")


class DbIndustrySummaryData(Data):
    """요약 카드 하나."""

    key: str = Field(description="카드 키")
    label: str = Field(description="카드 이름")
    value: str = Field(description="표기된 값")
    hint: Optional[str] = Field(default=None, description="설명")
    tone: Optional[float] = Field(default=None, description="색을 정하는 부호 (등락)")


class DbIndustrySummaryFetcher(DbFetcher[DbIndustrySummaryQueryParams, list[DbIndustrySummaryData]]):
    """최신 · 전년 대비 · 직전 대비 · 최근 3기간 평균 YoY · 올해 누적(금액) 또는 1년 평균(지수) · 1년 최고·최저."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustrySummaryQueryParams:
        return DbIndustrySummaryQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustrySummaryQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> dict[str, Any]:
        rows, meta = industry_dataset_rows(db, kwargs["run_model"], query.dataset, query.series)
        return {"rows": industry_cards(rows, meta["unit"]), "metadata": meta}

    @staticmethod
    def transform_data(query: DbIndustrySummaryQueryParams, data: dict[str, Any], **kwargs: Any) -> MetaResult[list[DbIndustrySummaryData]]:
        return MetaResult(result=[DbIndustrySummaryData.model_validate(d) for d in data["rows"]], metadata=data["metadata"])


# ── IndustryCompanies ──
class DbIndustryCompaniesQueryParams(QueryParams):
    """Industry Companies Query."""

    industry: str = Field(max_length=30, description="산업 코드")
    limit: int = Field(default=40, ge=1, le=200, description="최대 종목 수")


class DbIndustryCompaniesData(Data):
    """관련 종목 하나."""

    symbol: str = Field(description="종목 코드")
    name: Optional[str] = Field(default=None, description="종목명")
    market: str = Field(description="KR · US")
    sector: Optional[str] = Field(default=None, description="업종 (종목 마스터 값)")
    close: Optional[float] = Field(default=None, description="최근 종가")
    change_rate: Optional[float] = Field(default=None, description="최근 등락률 (%)")
    as_of: Optional[date_type] = Field(default=None, description="종가 기준일 (종목마다 다를 수 있다)")


class DbIndustryCompaniesFetcher(DbFetcher[DbIndustryCompaniesQueryParams, list[DbIndustryCompaniesData]]):
    """산업의 업종(industry_sectors)에 속한 활성 종목 — 시세가 있는 종목 먼저 (KR → US), 그다음 이름순."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> DbIndustryCompaniesQueryParams:
        return DbIndustryCompaniesQueryParams(**params)

    @staticmethod
    def extract_data(query: DbIndustryCompaniesQueryParams, credentials: Optional[dict[str, str]], *, db: Any, **kwargs: Any) -> list[dict[str, Any]]:
        m = MBS_IN_STBD_MST
        stocks: dict[str, Any] = {}
        for s in db.query(INDUSTRY_SECTORS).filter(INDUSTRY_SECTORS.industry_code == query.industry).all():
            column = m.industry if s.match_field == "industry" else m.sector
            for r in db.query(m).filter(m.country == s.market, column == s.sector_name, m.is_active.is_(True)).all():
                stocks.setdefault(r.ticker_cd, r)
        if not stocks:
            return []
        t = MBS_IN_STK_STBD
        last = (db.query(t.stk_cd, func.max(t.base_ymd).label("d")).filter(t.stk_cd.in_(list(stocks)))
                .group_by(t.stk_cd).subquery())
        bars = {b.stk_cd: b for b in db.query(t).join(last, (t.stk_cd == last.c.stk_cd) & (t.base_ymd == last.c.d)).all()}
        out = []
        for code, r in stocks.items():
            b = bars.get(code)
            out.append({"symbol": code, "name": r.ticker_nm, "market": r.country,
                        "sector": r.industry if r.country == "US" else r.sector,
                        "close": to_float(b.close_price) if b else None,
                        "change_rate": to_float(b.change_rate) if b else None,
                        "as_of": b.base_ymd if b else None})
        out.sort(key=lambda c: (c["close"] is None, c["market"] != "KR", c["name"] or c["symbol"]))
        return out[: query.limit]

    @staticmethod
    def transform_data(query: DbIndustryCompaniesQueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[DbIndustryCompaniesData]:
        return [DbIndustryCompaniesData.model_validate(d) for d in data]
