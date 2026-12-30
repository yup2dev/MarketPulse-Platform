"""대안 데이터 테마 도우미 — 모아 둔 원자료로 시계열 하나를 만드는 계산 (ThemeSeries).

테마 함수는 (계열 [(코드, 이름, {날짜: 값})], 단위, 설명) 을 낸다. 새 테마 = 함수 하나 + THEMES 한 줄 + 모델의 Literal.
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Callable, Optional

from MarketPulsePlatform.core.common import EmptyDataError
from MarketPulsePlatform.providers.models.altdata.utils.helpers import (
    Series, fetch, growth, observations, quarter_end, total, trailing_mean, value_at,
)

Theme = tuple[list[tuple[str, str, Series]], str, str]

PASSAGES = {"SUEZ": "수에즈", "MANDEB": "바브엘만데브", "CAPE": "희망봉", "HORMUZ": "호르무즈"}   # 마지막이 맨 위에 그려진다
#: 국채 선물 — 코드: 계약 하나의 액면 (달러)
TREASURY_FUTURES = {"042601": 200_000, "044601": 100_000, "043602": 100_000, "043607": 100_000, "020601": 100_000, "020604": 100_000}
ODM = {"2317": "폭스콘", "2382": "콴타", "3231": "위스트론"}
#: 이만큼 앞의 분기까지 데이터센터 예상치를 보인다
OUTLOOK_QUARTERS = 4
TOP_OWNERS = 6


def margin_debt() -> Theme:
    return [("MARGIN_DEBT", "마진부채", observations("margin_debt", "2000-01-01")["MARGIN_DEBT"])], "USD", "월말 잔액, 물가 조정 전"


def chokepoints() -> Theme:
    values = observations("chokepoints")
    return ([(code, name, trailing_mean(values[code], 7)) for code, name in PASSAGES.items() if code in values],
            "척", "하루 통항 척수, 7일 평균 · 위치 신호를 끈 배는 빠진다")


def net_liquidity() -> Theme:
    values = observations("liquidity")
    points = {}
    for d, soma in values["SOMA"].items():
        tga, rrp = value_at(values["TGA"], d, 7), value_at(values["RRP"], d, 7)
        if tga is not None and rrp is not None:
            points[d] = soma - tga - rrp
    return [("NET", "순유동성", points)], "USD", "연준 보유 채권 − 재무부 현금 − 역레포 (총자산 기준보다 조금 작다)"


def repo_rates() -> Theme:
    values = observations("repo_rates", "2024-01-01")
    names = {"SOFR": "SOFR", "EFFR": "연방기금 실효금리", "TARGET_UPPER": "목표 상단", "TARGET_LOWER": "목표 하단"}
    return [(c, n, values[c]) for c, n in names.items() if c in values], "%", "SOFR 이 목표 상단을 넘으면 단기 자금이 빠듯하다는 신호"


def treasury_shorts() -> Theme:
    values = observations("positioning")
    parts = [{d: -v * face for d, v in values.get(f"{code}/net", {}).items()} for code, face in TREASURY_FUTURES.items()]
    return [("SHORT", "순매도", total(parts))], "USD", "레버리지 펀드의 2~30년 국채 선물 순매도 액면 · 매주 화요일 기준"


def fed_odds() -> Theme:
    rows = fetch("SELECT meeting, outcome, probability FROM fed_odds WHERE asof = (SELECT MAX(asof) FROM fed_odds) AND meeting >= ? "
                 "ORDER BY meeting", date.today().isoformat())
    moves: dict[str, Series] = {"C": defaultdict(float), "0": defaultdict(float), "H": defaultdict(float)}
    for r in rows:   # C25 · C26 인하, H0 동결, H25 · H26 인상
        kind = "0" if r["outcome"] == "H0" else r["outcome"][0]
        moves[kind][r["meeting"]] += r["probability"] * 100
    asof = fetch("SELECT MAX(asof) AS asof FROM fed_odds")[0]["asof"]
    return ([("CUT", "인하", moves["C"]), ("HOLD", "동결", moves["0"]), ("HIKE", "인상", moves["H"])],
            "%", f"회의마다 예측시장 가격으로 본 확률 · {(asof or '')[:10]} 기준 · 먼 회의는 거래가 적다")


def ai_datacenters() -> Theme:
    """소유 회사별 전력(GW), 분기 말. 앞 분기는 지금 값에 Epoch 의 예상 증가분을 얹는다."""
    sites: dict[tuple[Optional[str], str], Series] = defaultdict(dict)
    for r in fetch("SELECT name, owner, date, power_mw FROM datacenter ORDER BY name, date"):
        sites[r["owner"], r["name"]][r["date"]] = r["power_mw"]
    if not sites:
        raise EmptyDataError("모아 둔 데이터센터가 없습니다.")
    now = date.today()
    ends, day = [], date(2023, 3, 31)
    while len([e for e in ends if e >= now]) <= OUTLOOK_QUARTERS:
        ends.append(day)
        day = quarter_end(day + timedelta(days=1))
    current = next(e for e in ends if e >= now)

    def power(day: str, owner: Optional[str] = None) -> float:
        """day 의 전력 합계 (GW) — owner 를 주면 그 회사만."""
        return sum(value_at(v, day) or 0 for (o, _), v in sites.items() if owner in (None, o)) / 1000

    owners = sorted({o for o, _ in sites if o}, key=lambda o: -power(now.isoformat(), o))[:TOP_OWNERS]
    columns: dict[str, Series] = {o: {} for o in owners} | {"OTHER": {}, "EST": {}}
    for end in ends:
        seen = min(end, now).isoformat()
        for o in owners:
            columns[o][end.isoformat()] = power(seen, o)
        everyone = power(seen)
        columns["OTHER"][end.isoformat()] = everyone - sum(columns[o][end.isoformat()] for o in owners)
        if end >= current:
            columns["EST"][end.isoformat()] = max(0.0, power(end.isoformat()) - everyone)
    names = {"OTHER": "그 밖", "EST": "예상"}
    return [(c, names.get(c, c), v) for c, v in columns.items()], "GW", "가동 중인 시설 전력 · 앞 분기는 Epoch AI 예상 · 대형 시설 위주 표본"


def taiwan_revenue() -> Theme:
    values = observations("taiwan_revenue")
    since = lambda s: {d: v for d, v in s.items() if d >= "2021-01-01"}
    return ([("2330", "TSMC", since(growth(values["2330"]))), ("ODM", "AI 서버 3사", since(growth(total(values[c] for c in ODM))))],
            "%", f"월 매출 전년 대비, 대만달러 · AI 서버 3사 = {' · '.join(ODM.values())}")


def stablecoins() -> Theme:
    return [("USD", "달러 스테이블코인", observations("stablecoins")["USD"])], "USD", "유통 중인 달러 연동 코인의 시가"


def stress() -> Theme:
    values = observations("stress", "2007-01-01")
    return [("FSI", "금융 스트레스", values["FSI"])], "", "0 = 평소 수준, 높을수록 불안"


THEMES: dict[str, tuple[str, Callable[[], Theme]]] = {
    "margin_debt": ("미국 마진부채", margin_debt),
    "chokepoints": ("해상 통로 통항", chokepoints),
    "net_liquidity": ("연준 순유동성", net_liquidity),
    "repo_rates": ("레포 금리와 정책금리", repo_rates),
    "treasury_shorts": ("헤지펀드 국채 선물 순매도", treasury_shorts),
    "fed_odds": ("FOMC 금리 확률", fed_odds),
    "ai_datacenters": ("AI 데이터센터 전력", ai_datacenters),
    "taiwan_revenue": ("대만 AI 공급망 매출", taiwan_revenue),
    "stablecoins": ("달러 스테이블코인", stablecoins),
    "stress": ("금융 스트레스 지수", stress),
}
THEME_CHOICES = [{"value": k, "label": name} for k, (name, _) in THEMES.items()]


def period_name(theme: str, day: str) -> str:
    """가로축 이름 — 데이터센터는 분기, 회의는 달, 나머지는 날짜 그대로."""
    if theme == "ai_datacenters":
        return f"{day[:4]}Q{(int(day[5:7]) - 1) // 3 + 1}"
    return f"{day[:4]}년 {day[5:7]}월" if theme == "fed_odds" else day


def theme_table(theme: str) -> dict[str, Any]:
    """테마 → {"rows": ThemeSeries 행, "metadata": {note, as_of, refs}}."""
    columns, unit, note = THEMES[theme][1]()
    rows = [{"date": d, "period": period_name(theme, d), "symbol": code, "name": name, "value": v, "unit": unit, "estimate": code == "EST"}
            for code, name, values in columns for d, v in values.items()]
    if not rows:
        raise EmptyDataError(f"{THEMES[theme][0]}: 보여 줄 값이 없습니다.")
    rows.sort(key=lambda r: r["date"])
    as_of = max(r["period"] for r in rows if not r["estimate"])
    return {"rows": rows, "metadata": {"note": note, "as_of": as_of, "refs": [{"y": 0, "label": "평소"}] if theme == "stress" else []}}
