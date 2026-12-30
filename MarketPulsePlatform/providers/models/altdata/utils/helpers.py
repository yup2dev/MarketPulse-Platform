"""대안 데이터 도우미 — altdata.db 를 읽기 전용으로 여는 곳과, 테마 · 표가 같이 쓰는 계산.

파일: 환경 변수 ALTDATA_DB, 없으면 저장소의 var/altdata.db. 파일이 없으면 EmptyDataError — 앱은 그대로 뜬다.
표:   dataset(출처 · 상태) · observation(dataset, symbol, date, value) · auction · datacenter · fed_odds(받은 시각별 확률)
      칸 이름은 채워 넣은 모델(finra FinraSeries · treasury TreasuryAuctions …)의 칸과 같다.
"""
import os
import sqlite3
from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable, Optional

from MarketPulsePlatform.core.common import EmptyDataError

DEFAULT_DB = Path(__file__).resolve().parents[5] / "var" / "altdata.db"

Series = dict[str, float]          # {날짜: 값}


# ── 읽기 ──────────────────────────────────────────────────────────────
def fetch(sql: str, *args: Any) -> list[dict[str, Any]]:
    """SELECT 하나 → 행. 파일 · 표가 없으면 EmptyDataError."""
    path = Path(os.environ.get("ALTDATA_DB") or DEFAULT_DB)
    if not path.is_file():
        raise EmptyDataError("모아 둔 대안 데이터가 아직 없습니다.")
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as con:
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, args)]
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                raise EmptyDataError("모아 둔 대안 데이터가 아직 없습니다.") from exc
            raise


def observations(dataset: str, since: str = "") -> dict[str, Series]:
    """데이터셋 → {계열: {날짜: 값}} (오래된 것부터)."""
    out: dict[str, Series] = defaultdict(dict)
    for r in fetch("SELECT symbol, date, value FROM observation WHERE dataset = ? AND date >= ? ORDER BY symbol, date", dataset, since):
        out[r["symbol"]][r["date"]] = r["value"]
    if not out:
        raise EmptyDataError(f"{dataset}: 모아 둔 값이 없습니다.")
    return out


# ── 계산 ──────────────────────────────────────────────────────────────
def trailing_mean(values: Series, days: int) -> Series:
    """달력 days 일 평균 — 그 사이 관측이 절반도 안 되면 뺀다."""
    out = {}
    for d in values:
        end = date.fromisoformat(d)
        window = [v for i in range(days) if (v := values.get((end - timedelta(days=i)).isoformat())) is not None]
        if len(window) * 2 > days:
            out[d] = sum(window) / len(window)
    return out


def value_at(values: Series, day: str, max_age: Optional[int] = None) -> Optional[float]:
    """day 또는 그 전 가장 가까운 날의 값. max_age(일)보다 오래됐으면 None — 빠진 구간을 옛 값으로 메우지 않는다."""
    days = list(values)
    i = bisect_right(days, day)
    if not i or max_age is not None and (date.fromisoformat(day) - date.fromisoformat(days[i - 1])).days > max_age:
        return None
    return values[days[i - 1]]


def growth(values: Series) -> Series:
    """월 값 → 1년 전 같은 달 대비 %."""
    return {d: (v / before - 1) * 100 for d, v in values.items() if (before := values.get(f"{int(d[:4]) - 1}{d[4:]}"))}


def total(parts: Iterable[Series]) -> Series:
    """모든 계열에 값이 있는 날만 더한다."""
    parts = list(parts)
    return {d: sum(p[d] for p in parts) for d in parts[0] if all(d in p for p in parts)} if parts else {}


def percentile(history: list[float], value: float) -> float:
    """history 안에서 value 의 자리 (0 = 가장 낮다, 100 = 가장 높다)."""
    below = sum(v < value for v in history)
    same = sum(v == value for v in history)
    return (below + (same - 1) / 2) / (len(history) - 1) * 100 if len(history) > 1 else 50.0


def quarter_end(day: date) -> date:
    first_of_next = date(day.year + (day.month > 9), (day.month - 1) // 3 * 3 % 12 + 4 if day.month <= 9 else 1, 1)
    return first_of_next - timedelta(days=1)
