"""FRED 테마 도우미 — 통계 몇 개로 만든 이야기 하나 · 직접 만든 테마 (ThemeSeries).

공식 문서: https://fred.stlouisfed.org/docs/api/fred/series_observations.html · https://fred.stlouisfed.org/docs/api/fred/series.html
"""
import asyncio
from typing import Any

from MarketPulsePlatform.core.common import EmptyDataError, InvalidParamsError
from MarketPulsePlatform.core.common.headlines import headline, money_text, percent_text
from MarketPulsePlatform.providers.models.fred.utils.helpers import SERIES_URL, fred_json, observations

#: 차트에 보일 첫 분기 — 헤드라인의 '처음' · '사상' 은 계열 전체로 따진다
THEME_START = "2000-01-01"
#: 테마 → 계열 {시리즈: (이름, 달러로 바꾸는 배수)} · 단위 · 헤드라인 재료
THEMES: dict[str, dict[str, Any]] = {
    "interest_vs_defense": {"series": {"A091RC1Q027SBEA": ("이자 지출", 1e9), "FDEFX": ("국방비", 1e9)}, "unit": "USD",
                            "note": "연율로 환산한 분기 값, 물가 조정 전"},
    "federal_debt": {"series": {"GFDEBTN": ("연방정부 부채", 1e6)}, "unit": "USD", "note": "분기 말 총부채, 물가 조정 전"},
    "it_investment": {"series": {"A679RC1Q027SBEA": ("IT 투자 비중", 1e9), "GDP": ("GDP", 1e9)}, "unit": "%",
                      "note": "민간의 정보처리장비 · 소프트웨어 투자 ÷ 명목 GDP"},
}
#: 계열 · 계산을 직접 고르는 테마
CUSTOM = "custom"
THEME_CHOICES = [*THEMES, CUSTOM]
MAX_SERIES = 6
MEASURE_CHOICES = [{"value": "value", "label": "값 그대로"}, {"value": "ratio", "label": "A ÷ B (%)"}, {"value": "yoy", "label": "전년 대비 (%)"}]
PERIOD_CHOICES = [{"value": "quarter", "label": "분기"}, {"value": "annual", "label": "연간"}]
#: 원래 주기 → 한 분기가 다 찼다고 볼 관측 수 (덜 찬 분기의 평균은 쓰지 않는다)
FULL_QUARTER = {"D": 55, "W": 12, "BW": 6, "M": 3, "Q": 1}
#: 연 · 반기로만 나오는 계열 → 한 해의 관측 수
FULL_YEAR = {"A": 1, "SA": 2}
MULTIPLIERS = {"Trillions of": 1e12, "Billions of": 1e9, "Millions of": 1e6, "Thousands of": 1e3}


async def theme_values(theme: str, api_key: str) -> dict[str, dict[str, float]]:
    """테마의 계열들 → {시리즈: {분기 첫날: 값}}."""
    ids = list(THEMES[theme]["series"])
    found = await asyncio.gather(*(observations(i, api_key) for i in ids))
    return dict(zip(ids, found))


def quarter_name(day: str) -> str:
    """'2026-07-01' → '2026Q3'."""
    return f"{day[:4]}Q{(int(day[5:7]) - 1) // 3 + 1}"


def streak(a: list[float], b: list[float]) -> int:
    """a 가 b 보다 큰 것이 끝에서부터 몇 번 이어지는가."""
    n = 0
    for x, y in zip(reversed(a), reversed(b)):
        if x <= y:
            break
        n += 1
    return n


def theme_table(theme: str, values: dict[str, dict[str, float]]) -> dict[str, Any]:
    """시리즈 값 → {"rows": ThemeSeries 행, "metadata": 헤드라인 …}. 모든 계열에 있는 분기만."""
    spec = THEMES[theme]
    ids = list(spec["series"])
    days = sorted(set.intersection(*(set(values[i]) for i in ids)))
    if not days:
        raise EmptyDataError(f"FRED {theme}: 겹치는 분기가 없습니다.")
    columns = {i: [values[i][d] * spec["series"][i][1] for d in days] for i in ids}
    if theme == "it_investment":
        columns = {ids[0]: [a / b * 100 for a, b in zip(columns[ids[0]], columns[ids[1]])]}
    main = columns[ids[0]]
    points = list(zip(days, main))
    if theme == "interest_vs_defense":
        defense = columns[ids[1]]
        n = streak(main, defense)
        title = (f"미국 정부 이자 지출, {n}분기 연속 국방비보다 많다" if n > 1 else
                 "미국 정부 이자 지출, 국방비를 넘어섰다" if n else "미국 정부 이자 지출, 아직 국방비보다 적다")
        sub = f"{quarter_name(days[-1])} 이자 {money_text(main[-1])} · 국방비 {money_text(defense[-1])}"
    elif theme == "federal_debt":
        title = headline("미국 정부 부채", points, step=1e12)
        sub = f"{quarter_name(days[-1])} {money_text(main[-1])}"
        if len(main) > 4:
            sub += f" · 1년 새 {money_text(main[-1] - main[-5])} 늘어" if main[-1] >= main[-5] else ""
    else:
        title = headline("미국 IT 투자의 GDP 비중", points, step=100, text=percent_text)
        peak = max(((v, d) for d, v in points if "1995" < d < "2003"), default=None)
        sub = f"{quarter_name(days[-1])} {percent_text(main[-1])}" + (
            f" · 닷컴 버블 때 최고 {percent_text(peak[0])} ({quarter_name(peak[1])})" if peak else "")
    rows = [{"date": d, "period": quarter_name(d), "symbol": i, "name": spec["series"][i][0], "value": columns[i][k], "unit": spec["unit"]}
            for k, d in enumerate(days) if d >= THEME_START for i in columns]
    return {"rows": rows, "metadata": {"headline": title, "subline": sub, "note": spec["note"], "as_of": quarter_name(days[-1]), "refs": []}}


# ── 직접 만든 테마 (theme=custom) ─────────────────────────────────────────
def split_series(value: Any) -> list[str]:
    """'unrate, DGS10' → ['UNRATE', 'DGS10'] — 중복은 빼고 순서는 그대로. 너무 많으면 ValueError."""
    ids = list(dict.fromkeys(s.strip().upper() for s in str(value or "").split(",") if s.strip()))
    if len(ids) > MAX_SERIES:
        raise ValueError(f"계열은 {MAX_SERIES}개까지 고를 수 있습니다")
    return ids


def unit_of(units: str) -> tuple[str, float]:
    """FRED 단위 → (단위, 곱할 수). 'Billions of Dollars' → ('USD', 1e9), 'Percent' → ('%', 1), 그 밖은 그대로."""
    if "Dollar" in units and "per" not in units.lower().split():
        return "USD", next((m for text, m in MULTIPLIERS.items() if units.startswith(text)), 1)
    return ("%", 1) if units.startswith("Percent") else (units, 1)


def averages(values: dict[str, float], key: Any, need: int) -> dict[str, float]:
    """{날짜: 값} → {key(날짜): 평균}. 양 끝(아직 다 차지 않은 기간)은 관측이 need 개보다 적으면 뺀다.

    가운데 빠진 달(통계 발표가 취소된 2025-10 처럼)은 남은 관측으로 평균을 낸다 — 한 달 때문에 한 해를 버리지 않는다."""
    groups: dict[str, list[float]] = {}
    for d, v in values.items():
        groups.setdefault(key(d), []).append(v)
    ends = {min(groups, default=None), max(groups, default=None)}
    return {k: sum(v) / len(v) for k, v in sorted(groups.items()) if len(v) >= need or k not in ends}


def by_period(values: dict[str, float], frequency: str, period: str) -> dict[str, float]:
    """원래 주기의 관측치 → {기간 첫날: 평균}. 다 차지 않은 분기 · 해는 뺀다."""
    def year(d: str) -> str:
        return f"{d[:4]}-01-01"

    if frequency in FULL_YEAR:
        if period != "annual":
            raise InvalidParamsError("1년(반년)에 한 번 나오는 계열이 있습니다 — 기간을 '연간' 으로 바꿔 주세요.")
        return averages(values, year, FULL_YEAR[frequency])
    out = averages(values, lambda d: f"{d[:4]}-{(int(d[5:7]) - 1) // 3 * 3 + 1:02d}-01", FULL_QUARTER.get(frequency, 1))
    return averages(out, year, 4) if period == "annual" else out


def growth_from_year_ago(values: dict[str, float]) -> dict[str, float]:
    """{날짜: 값} → {날짜: 전년 대비 %}. 1년 전이 0 이하면 뜻이 없어 뺀다."""
    before = {d: f"{int(d[:4]) - 1}{d[4:]}" for d in values}
    return {d: (v / values[before[d]] - 1) * 100 for d, v in values.items() if values.get(before[d], 0) > 0}


async def custom_table(ids: list[str], measure: str, period: str, api_key: str) -> dict[str, Any]:
    """고른 계열 · 계산 → {"rows": ThemeSeries 행, "metadata": {note, as_of, refs}}."""
    bodies = await asyncio.gather(*(fred_json(SERIES_URL, api_key, series_id=i) for i in ids))
    found = await asyncio.gather(*(observations(i, api_key) for i in ids))
    infos = [(body.get("seriess") or [{}])[0] for body in bodies]   # 'seriess' 는 FRED 응답 키 그대로
    units = [unit_of(info.get("units") or "") for info in infos]
    if measure != "yoy" and len({unit for unit, _ in units}) > 1:
        listed = " · ".join(dict.fromkeys(info.get("units") or "?" for info in infos))
        raise InvalidParamsError(f"단위가 다른 계열은 한 축에 그리거나 나눌 수 없습니다 ({listed}) — '전년 대비' 로 견줘 보세요.")
    columns = [{d: v * times for d, v in by_period(values, info.get("frequency_short") or "Q", period).items()}
               for values, info, (_, times) in zip(found, infos, units)]
    names = [info.get("title") or i for i, info in zip(ids, infos)]
    unit = units[0][0] if measure == "value" else "%"
    if measure == "yoy":
        columns = [growth_from_year_ago(c) for c in columns]
    elif measure == "ratio":
        a, b = columns
        ids, names, columns = ["RATIO"], [f"{names[0]} ÷ {names[1]}"], [{d: a[d] / b[d] * 100 for d in a if b.get(d, 0) > 0}]
    days = sorted({d for c in columns for d in c if d >= THEME_START})
    if not days:
        raise EmptyDataError("이 조건으로 계산할 수 있는 기간이 없습니다.")

    def label(d: str) -> str:
        return d[:4] if period == "annual" else quarter_name(d)

    rows = [{"date": d, "period": label(d), "symbol": i, "name": name, "value": c[d], "unit": unit}
            for d in days for i, name, c in zip(ids, names, columns) if d in c]
    note = ("연" if period == "annual" else "분기") + " 평균" + ("" if unit in ("USD", "%", "") else f" · 단위 {unit}")
    return {"rows": rows, "metadata": {"note": note, "as_of": label(days[-1]), "refs": []}}
