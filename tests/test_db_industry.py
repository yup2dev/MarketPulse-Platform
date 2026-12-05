"""db 산업 화면 — 카탈로그 행 · 데이터셋이 가리키는 등록 모델을 run_model 로 부르기 · 요약 카드 · 관련 기업."""
import asyncio
from datetime import date
from typing import Any, Optional

import pytest
from pydantic import Field

from MarketPulsePlatform.app.db.session import make_session_factory
from MarketPulsePlatform.core import ComputeFetcher, Data, EmptyDataError, Provider, QueryExecutor, QueryParams, Registry, Target
from MarketPulsePlatform.core.query import DbExtractor
from MarketPulsePlatform.providers.models.db import db_provider
from MarketPulsePlatform.providers.models.db.utils import schema as s
from MarketPulsePlatform.providers.models.db.utils.helpers import industry_cards

CALLS: list[dict[str, Any]] = []


class TradeQuery(QueryParams):
    flow: str = Field(default="export")
    category: Optional[str] = None
    start_date: Optional[date] = None


class TradeRow(Data):
    date: date
    value: float
    yoy: Optional[float] = None
    mom: Optional[float] = None


class TradeFetcher(ComputeFetcher[TradeQuery, list[TradeRow]]):
    """kosis 무역 모델 대신 — 받은 파라미터를 남기고 26개월을 준다 (최신이 위)."""

    @classmethod
    def transform_query(cls, params: dict[str, Any]) -> TradeQuery:
        return TradeQuery(**params)

    @classmethod
    def extract_data(cls, query, credentials, **kw):
        CALLS.append(query.model_dump())
        base = 100.0 if query.category == "dram" else 10.0
        out = []
        for k in range(26):                      # 2024-09 … 2026-10
            y, m = divmod(2024 * 12 + 8 + k, 12)
            out.append({"date": date(y, m + 1, 1), "value": base + k, "yoy": float(k), "mom": 1.0})
        return list(reversed(out))

    @classmethod
    def transform_data(cls, query, data, **kw):
        return [TradeRow.model_validate(d) for d in data]


demo = Provider(name="demo", description="테스트", fetcher_dict={"Trade": TradeFetcher})


@pytest.fixture(scope="module")
def executor(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "marketpulse.db"
    factory = make_session_factory(f"sqlite:///{path}")
    s.Base.metadata.create_all(factory.kw["bind"])
    with factory() as db:
        db.add_all([
            s.INDUSTRIES(industry_code="semiconductor", name="반도체", sort_seq=10, new_yn="N", use_yn="Y"),
            s.INDUSTRIES(industry_code="battery", name="2차전지", sort_seq=20, new_yn="Y", use_yn="Y"),
            s.INDUSTRIES(industry_code="old", name="숨김", sort_seq=0, new_yn="N", use_yn="N"),
            s.INDUSTRY_DATASETS(dataset_id="semi-exports", industry_code="semiconductor", group_name="수출", name="반도체 수출",
                                provider="demo", model="Trade", params="flow=export", unit="USD", sort_seq=0, use_yn="Y"),
            s.INDUSTRY_DATASETS(dataset_id="semi-index", industry_code="semiconductor", group_name="생산", name="반도체 생산",
                                provider="demo", model="Trade", params=None, unit="2020=100", sort_seq=10, use_yn="Y"),
            s.INDUSTRY_DATASET_SERIES(dataset_id="semi-exports", series_seq=0, series_code="semiconductor", label="전체",
                                      series_params="category=semiconductor"),
            s.INDUSTRY_DATASET_SERIES(dataset_id="semi-exports", series_seq=1, series_code="dram", label="DRAM",
                                      series_params="category=dram"),
            s.INDUSTRY_DATASET_SERIES(dataset_id="semi-index", series_seq=0, series_code="production", label="생산",
                                      series_params="category=semiconductor"),
            s.INDUSTRY_SECTORS(industry_code="semiconductor", market="KR", sector_name="반도체 제조업", match_field="sector"),
            s.INDUSTRY_SECTORS(industry_code="semiconductor", market="US", sector_name="Semiconductors", match_field="industry"),
            s.MBS_IN_STBD_MST(ticker_cd="005930", ticker_nm="삼성전자", asset_type="stock", sector="반도체 제조업", country="KR", is_active=True),
            s.MBS_IN_STBD_MST(ticker_cd="NVDA", ticker_nm="NVIDIA", asset_type="stock", sector="Technology", industry="Semiconductors",
                              country="US", is_active=True),
            s.MBS_IN_STBD_MST(ticker_cd="AMD", ticker_nm="AMD", asset_type="stock", sector="Technology", industry="Semiconductors",
                              country="US", is_active=True),
            s.MBS_IN_STBD_MST(ticker_cd="GONE", ticker_nm="상폐", asset_type="stock", sector="반도체 제조업", country="KR", is_active=False),
            s.MBS_IN_STK_STBD(stk_cd="005930", stk_nm="삼성전자", close_price=70000, change_rate=-1.0, base_ymd=date(2026, 11, 27)),
            s.MBS_IN_STK_STBD(stk_cd="005930", stk_nm="삼성전자", close_price=71000, change_rate=1.4, base_ymd=date(2026, 11, 28)),
            s.MBS_IN_STK_STBD(stk_cd="NVDA", stk_nm="NVIDIA", close_price=150, change_rate=2.0, base_ymd=date(2026, 11, 28)),
        ])
        db.commit()
    reg = Registry()
    reg.add(db_provider)
    reg.add(demo)
    return QueryExecutor(reg, extractors={Target.DB: DbExtractor(factory)})


def q(executor, model, **params):
    return asyncio.run(executor.execute("db", model, params))


def test_list_and_datasets_are_catalog_rows(executor):
    rows = q(executor, "IndustryList").to_records()
    assert [(r["industry"], r["dataset_count"], r["is_new"]) for r in rows] == [("semiconductor", 2, False), ("battery", 0, True)]
    ds = q(executor, "IndustryDatasets", industry="semiconductor").to_records()
    assert [d["dataset"] for d in ds] == ["semi-exports", "semi-index"]
    assert ds[0]["params"] == {"flow": "export"} and ds[0]["series"][1] == {"code": "dram", "label": "DRAM", "params": {"category": "dram"}}
    assert [r["code"] for r in q(executor, "IndustrySeries", dataset="semi-exports").to_records()] == ["semiconductor", "dram"]


def test_data_calls_the_dataset_model_with_series_params(executor):
    CALLS.clear()
    res = q(executor, "IndustryData", dataset="semi-exports", series="dram", period="1y", rate="mom")
    rows = res.to_records()
    assert CALLS[-1]["flow"] == "export" and CALLS[-1]["category"] == "dram" and CALLS[-1]["start_date"].month == 1
    assert len(rows) == 12 and str(rows[0]["date"]) == "2025-11-01" and str(rows[-1]["date"]) == "2026-10-01"   # 오름차순, 마지막에서 12개월
    assert rows[-1]["value"] == 125.0 and rows[-1]["rate"] == 1.0 and rows[-1]["series"] == "dram"
    assert res.extra["metadata"]["unit"] == "USD" and res.extra["metadata"]["series_label"] == "DRAM"
    recent = q(executor, "IndustryData", dataset="semi-exports", series="nope", order="desc", limit=3).to_records()
    assert [str(r["date"]) for r in recent] == ["2026-10-01", "2026-09-01", "2026-08-01"] and recent[0]["series"] == "semiconductor"


def test_unknown_dataset_is_empty(executor):
    with pytest.raises(EmptyDataError):
        q(executor, "IndustryData", dataset="nope")


def test_summary_cards_amount_and_index(executor):
    usd = {c["key"]: c for c in q(executor, "IndustrySummary", dataset="semi-exports").to_records()}
    assert usd["latest"]["value"] == "$35" and usd["latest"]["label"] == "최신 (2026-10)"
    assert usd["yoy"]["value"] == "+25.0%" and "ytd" in usd and "avg12" not in usd
    idx = {c["key"]: c for c in q(executor, "IndustrySummary", dataset="semi-index").to_records()}
    assert "avg12" in idx and idx["range"]["value"] == "35.0 · 24.0"


def test_cards_ytd_compares_same_months():
    rows = [{"date": f"2025-{m:02d}-01", "value": 10.0, "yoy": None, "mom": None} for m in range(1, 13)]
    rows += [{"date": f"2026-{m:02d}-01", "value": 12.0, "yoy": 20.0, "mom": 0.0} for m in range(1, 4)]
    ytd = next(c for c in industry_cards(rows, "USD") if c["key"] == "ytd")
    assert ytd["value"] == "+20.0%" and ytd["hint"].startswith("2026년 3개월")


def test_companies_match_sectors_and_latest_bar(executor):
    rows = q(executor, "IndustryCompanies", industry="semiconductor").to_records()
    assert [r["symbol"] for r in rows] == ["005930", "NVDA", "AMD"]          # 시세 있는 KR → US, 시세 없는 종목은 뒤
    assert rows[0]["close"] == 71000.0 and rows[0]["as_of"] == date(2026, 11, 28) and rows[1]["sector"] == "Semiconductors"
