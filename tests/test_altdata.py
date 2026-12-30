"""대안 데이터(altdata) — 모아 둔 SQLite 를 읽어 테마 · 포지션 · 입찰 · 목록으로 만든다."""
import sqlite3
from datetime import date, timedelta

import pytest

from MarketPulsePlatform.core.common import EmptyDataError
from MarketPulsePlatform.providers.models.altdata import altdata_provider
from MarketPulsePlatform.providers.models.altdata.utils import helpers, themes
from tests.test_providers_us import execute

SCHEMA = """
CREATE TABLE dataset (dataset TEXT PRIMARY KEY, title TEXT, source TEXT, source_url TEXT, topic TEXT, topic_url TEXT, frequency TEXT,
    terms TEXT, rows INTEGER, last_date TEXT, fetched_at TEXT, status TEXT, message TEXT);
CREATE TABLE observation (dataset TEXT, symbol TEXT, date TEXT, value REAL, PRIMARY KEY (dataset, symbol, date));
CREATE TABLE auction (cusip TEXT, date TEXT, term TEXT, reopening INTEGER, offering REAL, high_yield REAL,
    bid_to_cover REAL, dealer_pct REAL, direct_pct REAL, indirect_pct REAL);
CREATE TABLE datacenter (name TEXT, date TEXT, owner TEXT, country TEXT, power_mw REAL);
CREATE TABLE fed_odds (asof TEXT, meeting TEXT, outcome TEXT, probability REAL, volume REAL);
"""


@pytest.fixture
def store(tmp_path, monkeypatch):
    """빈 altdata.db — put(표, 행 …) 으로 채운다."""
    path = tmp_path / "altdata.db"
    monkeypatch.setenv("ALTDATA_DB", str(path))
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)

    def put(table, *rows):
        con.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)
        con.commit()

    yield put
    con.close()


def series(dataset, code, values):
    return [(dataset, code, d, v) for d, v in values.items()]


def theme(name):
    result = execute(altdata_provider, "ThemeSeries", {"theme": name})
    return sorted(result.to_records(), key=lambda r: str(r["date"]))


def test_missing_file_and_empty_store_are_empty_data(tmp_path, monkeypatch, store):
    with pytest.raises(EmptyDataError):
        theme("margin_debt")
    monkeypatch.setenv("ALTDATA_DB", str(tmp_path / "none.db"))
    with pytest.raises(EmptyDataError):
        execute(altdata_provider, "DatasetCatalog", {})
    assert not (tmp_path / "none.db").exists()                                                  # 읽기만 — 파일을 만들지 않는다


def test_net_liquidity_does_not_fill_a_gap_with_old_cash(store):
    store("observation", *series("liquidity", "SOMA", {"2026-01-07": 100.0, "2026-01-14": 110.0, "2026-03-04": 120.0}),
          *series("liquidity", "TGA", {"2026-01-06": 10.0, "2026-01-14": 20.0}),
          *series("liquidity", "RRP", {"2026-01-07": 1.0, "2026-01-14": 2.0, "2026-03-04": 3.0}))
    assert [(str(r["date"])[:10], r["value"]) for r in theme("net_liquidity")] == [("2026-01-07", 89), ("2026-01-14", 88)]


def test_treasury_shorts_are_face_value_of_every_contract(store):
    for code in themes.TREASURY_FUTURES:
        store("observation", ("positioning", f"{code}/net", "2026-12-21", -10.0))
    store("observation", ("positioning", "042601/net", "2026-12-14", -10.0))                      # 한 계약뿐인 주는 뺀다
    assert [r["value"] for r in theme("treasury_shorts")] == [10 * 200_000 + 50 * 100_000]


def test_fed_odds_use_the_latest_snapshot_and_add_up_moves(store):
    soon = (date.today() + timedelta(days=20)).isoformat()
    old = [("2026-01-01T00:00", soon, "H25", 1.0, 1)]
    new = [("2026-01-02T00:00", soon, k, p, 1) for k, p in {"C26": .05, "C25": .05, "H0": .3, "H25": .5, "H26": .1}.items()]
    store("fed_odds", *old, *new, ("2026-01-02T00:00", "2020-01-01", "H0", 1.0, 1))               # 지난 회의는 뺀다
    assert {r["name"]: round(r["value"]) for r in theme("fed_odds")} == {"인하": 10, "동결": 30, "인상": 60}


def test_datacenter_outlook_only_adds_the_expected_part(store):
    today = date.today()
    store("datacenter", ("A", "2024-01-15", "Meta", None, 1000.0), ("B", "2024-01-15", None, None, 500.0),
          ("A", (today + timedelta(days=200)).isoformat(), "Meta", None, 3000.0))
    rows = theme("ai_datacenters")
    last = {r["symbol"]: r for r in rows if r["period"] == rows[-1]["period"]}
    assert last["Meta"]["value"] == 1 and last["OTHER"]["value"] == 0.5
    assert last["EST"]["value"] == 2 and last["EST"]["estimate"] is True


def test_smoothing_and_ranks():
    days = {f"2026-01-{d:02d}": float(d) for d in range(1, 8)}
    assert helpers.trailing_mean(days, 7) == {"2026-01-04": 2.5, "2026-01-05": 3, "2026-01-06": 3.5, "2026-01-07": 4}
    assert [helpers.percentile([1, 2, 3, 4, 5], v) for v in (1, 3, 5)] == [0, 50, 100]
    assert [helpers.quarter_end(date(2026, m, 9)).isoformat() for m in (2, 6, 12)] == ["2026-03-31", "2026-06-30", "2026-12-31"]


def test_positioning_change_and_place_in_range(store):
    store("observation", *[("positioning", f"088691/{k}", f"2026-12-{d:02d}", v) for d, net in ((7, 10.0), (14, 30.0), (21, 20.0))
                           for k, v in (("net", net), ("oi", 100.0))])
    row, = execute(altdata_provider, "FuturesPositioning", {}).to_records()
    assert (row["name"], row["net"], row["change"], row["net_pct_oi"], row["percentile"]) == ("금", 20, -10, 20, 50)


def test_auction_cover_against_the_last_six_of_the_same_term(store):
    for i in range(7):
        store("auction", (f"C{i}", f"2026-{i + 1:02d}-10", "10Y", 0, 4e10, 4.5, 2.5 if i < 6 else 2.3, 10, 20, 70))
    store("auction", ("X", "2026-08-01", "2Y", 1, 6e10, 4.0, 2.6, 10, 20, 70))
    rows = execute(altdata_provider, "TreasuryAuctions", {"limit": 2}).to_records()
    assert [(r["term"], r["cover_vs_avg"], r["reopening"]) for r in rows] == [("2Y", None, True), ("10Y", -0.2, False)]


def test_catalog_caps_projected_dates_at_today(store):
    store("dataset", ("a", "A", "S", "https://s", None, None, "일", "공개", 3, "2099-01-01", "2026-12-30T00:00:00+00:00", "ok", None),
          ("b", "B", "S", "https://s", None, None, "일", "공개", 0, None, None, "failed", "HTTPError"))
    a, b = execute(altdata_provider, "DatasetCatalog", {}).to_records()
    assert str(a["data_as_of"])[:10] == date.today().isoformat() and b["data_as_of"] is None and b["status"] == "failed"
