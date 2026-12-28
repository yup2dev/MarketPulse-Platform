"""SEC 테마 도우미 — 여러 회사를 달력 분기로 맞춰 합치기 · 추정 · 직접 만든 테마 (ThemeSeries).

공식 문서: https://www.sec.gov/search-filings/edgar-application-programming-interfaces (companyconcept)
"""
import asyncio
import time
import weakref
from datetime import date, timedelta
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import EmptyDataError, HttpStatusError, InvalidParamsError
from MarketPulsePlatform.core.common.headlines import headline, money_text, new_level, percent_text
from MarketPulsePlatform.providers.models.sec.utils.helpers import (
    DERIVED, INSTANT_STATEMENTS, STATEMENTS, cik_for, headers, line_values, normalize_symbol,
)

CONCEPT_URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{tag}.json"
#: 초당 10회 제한 — 동시 4건, 슬롯마다 0.5초 이상 점유 (≤ 8건/초). 이벤트 루프마다 따로 만든다.
CONCURRENCY = 4
SLOT_SECONDS = 0.5
_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()

#: 받은 태그를 한 시간 프로세스에 둔다 — 테마 위젯 여럿이 같은 태그(설비투자)를 한꺼번에 찾는다. {(CIK, 태그): (받은 때, 응답)}
CONCEPT_TTL = 60 * 60
_concepts: dict[tuple[int, str], tuple[float, dict[str, Any]]] = {}

HYPERSCALERS = {"AMZN": "아마존", "MSFT": "마이크로소프트", "GOOGL": "알파벳", "META": "메타", "ORCL": "오라클"}
AI_CHIPS = {"NVDA": "엔비디아", "AVGO": "브로드컴", "MU": "마이크론", "AMD": "AMD"}
NAMES = {**HYPERSCALERS, **AI_CHIPS}
#: 테마 → 회사 {종목: 이름} · 계정 (STATEMENTS 의 재무제표, 이름)
THEMES: dict[str, dict[str, Any]] = {
    "hyperscaler_capex": {"companies": HYPERSCALERS, "lines": [("cash_flow", "Capital Expenditure")]},
    "hyperscaler_cash": {"companies": HYPERSCALERS, "lines": [("cash_flow", "Capital Expenditure"), ("cash_flow", "Operating Cash Flow")]},
    "ai_chip_revenue": {"companies": AI_CHIPS, "lines": [("income", "Revenue")]},
}
#: 회사 · 항목 · 계산을 직접 고르는 테마
CUSTOM = "custom"
THEME_CHOICES = [*THEMES, CUSTOM]
#: 분기 차트에 보일 분기 수
THEME_QUARTERS = 24
#: 직접 만든 테마 — 분기 차트에 보일 분기 수 · 한 번에 묶을 수 있는 회사 수
CUSTOM_QUARTERS = 40
#: 이보다 오래 값이 없으면 지금의 테마로 그리지 않는다 (분기)
MAX_LAG = 4
MAX_COMPANIES = 10
#: 추정 — 최근 1년의 분기 평균 증가율이 다음 분기부터 분기마다 이만큼씩으로 줄어든다고 본다
DAMPING = 0.5


#: 직접 만들 때 고르는 항목 {STATEMENTS 의 계정: (화면 이름, 재무제표)} — 달러 금액만
ITEMS: dict[str, tuple[str, str]] = {
    "Revenue": ("매출", "income"), "Gross Profit": ("매출총이익", "income"), "Operating Income": ("영업이익", "income"),
    "Net Income": ("순이익", "income"), "Research & Development": ("연구개발비", "income"),
    "Operating Cash Flow": ("영업현금흐름", "cash_flow"), "Capital Expenditure": ("설비투자", "cash_flow"),
    "Free Cash Flow": ("잉여현금흐름", "cash_flow"), "Share Repurchases": ("자사주 매입", "cash_flow"),
    "Dividends Paid": ("배당금", "cash_flow"), "Stock-based Compensation": ("주식 보상", "cash_flow"),
    "Cash & Equivalents": ("현금", "balance"), "Inventory": ("재고", "balance"), "Long-term Debt": ("장기 부채", "balance"),
    "Total Assets": ("총자산", "balance"), "Total Equity": ("자본", "balance"),
}
GROUPS = {"income": "손익", "cash_flow": "현금흐름", "balance": "재무상태"}
ITEM_CHOICES = [{"value": k, "label": label, "group": GROUPS[statement]} for k, (label, statement) in ITEMS.items()]
MEASURE_CHOICES = [{"value": "stack", "label": "회사별로 쌓기"}, {"value": "total", "label": "합계"},
                   {"value": "ratio", "label": "A ÷ B (%)"}, {"value": "yoy", "label": "합계의 전년 대비 (%)"}]
PERIOD_CHOICES = [{"value": "quarter", "label": "분기"}, {"value": "annual", "label": "연간"}]


def split_symbols(value: Any) -> list[str]:
    """'amzn, brk.b ,AMZN' → ['AMZN', 'BRK-B'] — 중복은 빼고 순서는 그대로. 너무 많으면 ValueError."""
    symbols = list(dict.fromkeys(s for s in (normalize_symbol(x) for x in str(value or "").split(",")) if s))
    if len(symbols) > MAX_COMPANIES:
        raise ValueError(f"회사는 {MAX_COMPANIES}개까지 묶을 수 있습니다")
    return symbols


async def concept(cik: int, tag: str) -> dict[str, Any]:
    """회사 하나의 us-gaap 태그 하나 → {"units": …}. 쓰지 않는 태그(404)는 빈 dict."""
    sem = _semaphores.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(CONCURRENCY))
    async with sem:
        at, kept = _concepts.get((cik, tag), (0.0, {}))   # 줄 서는 동안 다른 요청이 받아 뒀을 수 있다
        if time.time() - at < CONCEPT_TTL:
            return kept
        request, _ = await asyncio.gather(
            http.amake_json_request(CONCEPT_URL.format(cik=cik, tag=tag), headers=headers(), timeout=30),
            asyncio.sleep(SLOT_SECONDS), return_exceptions=True)
    if isinstance(request, HttpStatusError) and request.detail.get("upstream_status") == 404:
        request = {}
    if isinstance(request, BaseException):
        raise request
    _concepts[(cik, tag)] = (time.time(), {"units": (request or {}).get("units", {})})
    return _concepts[(cik, tag)][1]


def calendar_quarter(f: dict[str, Any]) -> str:
    """결산월이 다른 회사를 맞추려고 기간의 가운데 날이 든 달력 분기로 — 6~8월(오라클) · 8~10월(엔비디아) → Q3."""
    # 잔액(시작일 없음)은 같은 분기의 흐름 값과 한 칸에 놓이게 기간 말에서 반 분기 앞
    middle = f["start"] + (f["end"] - f["start"]) / 2 if f.get("start") else f["end"] - timedelta(days=45)
    return f"{middle.year}Q{(middle.month - 1) // 3 + 1}"


async def company_quarters(symbol: str, statement: str, line: str) -> dict[str, float]:
    """회사 하나 · 계정 하나 → {달력 분기: 값}. 계산 계정(잉여현금흐름)은 두 계정의 차이."""
    for _, name, plus, minus in DERIVED:
        if name == line:
            a, b = await asyncio.gather(company_quarters(symbol, statement, plus), company_quarters(symbol, statement, minus))
            return {q: a[q] - b[q] for q in a if q in b}
    tags, unit = next((tags, unit) for name, tags, unit, _ in STATEMENTS[statement] if name == line)
    cik, _ = await cik_for(symbol)
    found = await asyncio.gather(*(concept(cik, tag) for tag in tags))
    facts = {"facts": {"us-gaap": dict(zip(tags, found))}}
    return {calendar_quarter(f): float(f["val"]) for _, f in sorted(line_values(facts, statement, tags, unit, "quarter").items())}


async def fetch_lines(pairs: list[tuple[str, str, str]]) -> list[dict[str, float]]:
    """[(재무제표, 계정, 종목)] → [{분기: 값}]. 한 회사라도 못 받으면 합계가 틀리므로 오류를 그대로 올린다."""
    for symbol in dict.fromkeys(s for _, _, s in pairs):   # 티커 표를 먼저 한 번만 받고, 없는 종목은 여기서 알린다
        await cik_for(symbol)
    return list(await asyncio.gather(*(company_quarters(s, statement, line) for statement, line, s in pairs)))


async def theme_quarters(theme: str) -> dict[str, dict[str, dict[str, float]]]:
    """테마의 {계정: {종목: {분기: 값}}}."""
    spec = THEMES[theme]
    pairs = [(statement, line, s) for statement, line in spec["lines"] for s in spec["companies"]]
    found = await fetch_lines(pairs)
    out: dict[str, dict[str, dict[str, float]]] = {}
    for (_, line, s), values in zip(pairs, found):
        out.setdefault(line, {})[s] = values
    return out


def quarter_after(q: str, n: int = 1) -> str:
    at = int(q[:4]) * 4 + int(q[5]) - 1 + n
    return f"{at // 4}Q{at % 4 + 1}"


def quarter_start(q: str) -> str:
    return f"{q[:4]}-{int(q[5]) * 3 - 2:02d}-01"


def this_quarter() -> str:
    today = date.today()
    return f"{today.year}Q{(today.month - 1) // 3 + 1}"


def common_quarters(columns: list[dict[str, float]]) -> list[str]:
    """모든 열에 값이 있는 분기 중 마지막부터 끊기지 않고 이어지는 구간 (오래된 것부터)."""
    shared = set.intersection(*(set(c) for c in columns)) if columns else set()
    out: list[str] = []
    q = max(shared, default=None)
    while q in shared:
        out.append(q)
        q = quarter_after(q, -1)
    return out[::-1]


def project(totals: dict[str, float], base: str, count: int) -> dict[str, float]:
    """base 분기 다음 count 분기 추정 — 최근 1년의 분기 평균 증가율에서 시작해 분기마다 DAMPING 배로 줄인다."""
    growth = (totals[base] / totals[quarter_after(base, -4)]) ** 0.25 - 1
    out, value = {}, totals[base]
    for n in range(1, count + 1):
        growth *= DAMPING
        value *= 1 + growth
        out[quarter_after(base, n)] = value
    return out


def look_back(totals: dict[str, float], base: str) -> tuple[int, int]:
    """같은 방법을 지난 해마다 써 봤을 때 (되짚은 해 수, 실제가 추정보다 컸던 해 수) — 같은 분기에 서서 다음 해를 추정."""
    years = above = 0
    number, count = int(base[5]), 8 - int(base[5])
    for year in range(int(min(totals)[:4]), int(base[:4])):
        at, target = f"{year}Q{number}", [f"{year + 1}Q{n}" for n in range(1, 5)]
        if quarter_after(at, -4) not in totals or any(q not in totals for q in target):
            continue
        guess = {**totals, **project(totals, at, count)}
        years += 1
        above += sum(totals[q] for q in target) > sum(guess[q] for q in target)
    return years, above


def outlook(companies: dict[str, str], values: dict[str, dict[str, float]], quarters: list[str]) -> dict[str, Any]:
    """연간 합계 — 네 분기가 다 있는 해 + 올해(남은 분기 추정) · 내년(전부 추정)."""
    totals = {q: sum(values[s][q] for s in companies) for q in quarters}
    base = quarters[-1]
    last_year = int(base[:4]) + 1
    guess = project(totals, base, 8 - int(base[5]))
    rows, sums, actuals = [], {}, {}
    for year in range(int(quarters[0][:4]), last_year + 1):
        qs = [f"{year}Q{n}" for n in range(1, 5)]
        if any(q not in totals and q not in guess for q in qs):
            continue
        done = [q for q in qs if q in totals]
        actuals[year] = sum(totals[q] for q in done)
        sums[year] = actuals[year] + sum(guess.get(q, 0) for q in qs)
        row = {"date": f"{year}-01-01", "period": str(year), "unit": "USD"}
        if done:
            rows += [{**row, "symbol": s, "name": name, "value": sum(values[s][q] for q in done)} for s, name in companies.items()]
        if len(done) < 4:
            rows.append({**row, "symbol": "EST", "name": "추정", "value": sums[year] - actuals[year], "estimate": True})
    years, above = look_back(totals, base)
    note = ("추정은 자체 계산 — 증가율이 분기마다 절반으로 줄어든다고 가정, 증권사 전망 아님"
            + (f" (지난 {years}년에 대 보면 {above}년은 실제가 더 컸음)" if years else ""))
    return {"rows": rows, "sums": sums, "actuals": actuals, "totals": totals, "base": base, "last_year": last_year, "note": note}


def capex_table(companies: dict[str, str], values: dict[str, dict[str, float]], quarters: list[str]) -> dict[str, Any]:
    """하이퍼스케일러 연간 설비투자 + 내년까지 추정."""
    out = outlook(companies, values, quarters)
    totals, base, sums, actuals, last_year = (out[k] for k in ("totals", "base", "sums", "actuals", "last_year"))
    past = [sums[y] for y in sums if f"{y}Q4" in totals]
    subject = f"하이퍼스케일러 {len(companies)}사 설비투자"
    level = new_level(sums[last_year], past, 1e12)
    crossing = next((y for y in sums if level and sums[y] >= level), last_year)
    if level and actuals[crossing] >= level:
        title = f"{subject}, {crossing}년 처음으로 {money_text(level)} 넘었다"
    elif level:
        title = f"{subject}, {crossing}년 처음으로 {money_text(level)} 넘을 전망"
    else:
        title = f"{subject}, {last_year}년 {money_text(sums[last_year])}" + ("로 사상 최대 전망" if past and sums[last_year] > max(past) else " 전망")
    return {"rows": out["rows"], "metadata": {
        "headline": title,
        "subline": f"{base} 한 분기에 {money_text(totals[base])} · 이 수준에 머물러도 {last_year}년 {money_text(totals[base] * 4)}, 자체 추정 {money_text(sums[last_year])}",
        "note": out["note"],
        "as_of": base, "refs": [{"y": level, "label": money_text(level)}] if level else []}}


def theme_table(theme: str, lines: dict[str, dict[str, dict[str, float]]]) -> dict[str, Any]:
    """{계정: {종목: {분기: 값}}} → {"rows": ThemeSeries 행, "metadata": 헤드라인 …}."""
    companies = THEMES[theme]["companies"]
    quarters = common_quarters([c for by_company in lines.values() for c in by_company.values()])
    if len(quarters) < 5:
        raise EmptyDataError(f"SEC {theme}: 모든 회사가 보고한 분기가 5개보다 적습니다.")
    first, *rest = lines.values()
    if theme == "hyperscaler_capex":
        return capex_table(companies, first, quarters)
    totals = {q: sum(first[s][q] for s in companies) for q in quarters}
    base = quarters[-1]
    shown = quarters[-THEME_QUARTERS:]
    if theme == "hyperscaler_cash":
        cash = {q: sum(rest[0][s][q] for s in companies) for q in quarters}
        ratio = {q: totals[q] / cash[q] * 100 for q in quarters if cash[q] > 0}
        subject = f"하이퍼스케일러 {len(companies)}사의 영업현금흐름 대비 설비투자"
        return {"rows": [{"date": quarter_start(q), "period": q, "symbol": "TOTAL", "name": "설비투자 ÷ 영업현금흐름", "value": ratio[q], "unit": "%"}
                         for q in shown if q in ratio],
                "metadata": {
                    "headline": headline(subject, list(ratio.items()), step=100, text=percent_text,
                                         first=f"하이퍼스케일러 {len(companies)}사, 처음으로 번 현금보다 더 많이 투자했다"),
                    "subline": f"{base} 설비투자 {money_text(totals[base])} · 영업현금흐름 {money_text(cash[base])}",
                    "note": f"100% 를 넘으면 모자란 돈을 쌓아 둔 현금 · 빚으로 메운다는 뜻 · {quarters[0][:4]}년부터의 기록", "as_of": base,
                    "refs": [{"y": 100, "label": "번 현금 = 투자"}]}}
    year_ago = totals[quarter_after(base, -4)]
    return {"rows": [{"date": quarter_start(q), "period": q, "symbol": s, "name": name, "value": first[s][q], "unit": "USD"}
                     for q in shown for s, name in companies.items()],
            "metadata": {"headline": headline(f"AI 반도체 {len(companies)}사 분기 매출", list(totals.items()), step=1e11),
                         "subline": f"{base} {money_text(totals[base])} · 1년 전의 {totals[base] / year_ago:.1f}배",
                         "note": "회사 전체 매출 — AI 가 아닌 사업도 들어 있음", "as_of": base, "refs": []}}


# ── 직접 만든 테마 (theme=custom) ─────────────────────────────────────────
def is_balance(item: str) -> bool:
    return ITEMS[item][1] in INSTANT_STATEMENTS


def by_year(values: dict[str, float], balance: bool) -> dict[str, float]:
    """분기 값 → 네 분기가 다 있는 해만 {연도: 합계}. 잔액은 4분기 말 값."""
    years = [y for y in sorted({q[:4] for q in values}) if all(f"{y}Q{n}" in values for n in range(1, 5))]
    return {y: values[f"{y}Q4"] if balance else sum(values[f"{y}Q{n}"] for n in range(1, 5)) for y in years}


def growth_from_year_ago(values: dict[str, float]) -> dict[str, float]:
    """{기간: 값} → {기간: 전년 대비 %}. 1년 전이 0 이하면 뜻이 없어 뺀다."""
    before = {p: quarter_after(p, -4) if "Q" in p else str(int(p) - 1) for p in values}
    return {p: (v / values[before[p]] - 1) * 100 for p, v in values.items() if values.get(before[p], 0) > 0}


async def custom_table(symbols: list[str], item: str, measure: str, period: str, base_symbols: list[str],
                       base_item: Optional[str], projection: bool) -> dict[str, Any]:
    """고른 회사 · 항목 · 계산 → {"rows": ThemeSeries 행, "metadata": {note, as_of, refs}}."""
    under = base_symbols or symbols
    pairs = [(ITEMS[item][1], item, s) for s in symbols] + (
        [(ITEMS[base_item][1], base_item, s) for s in under] if measure == "ratio" else [])
    found = await fetch_lines(pairs)
    for (_, line, s), values in zip(pairs, found):
        if not values:
            raise EmptyDataError(f"{s}: SEC 공시에 {ITEMS[line][0]} 값이 없습니다 (해외 기업이거나 다른 이름으로 신고) — 이 회사를 빼거나 다른 항목을 골라 주세요.")
        if max(values) < quarter_after(this_quarter(), -MAX_LAG):
            raise EmptyDataError(f"{s}: {ITEMS[line][0]} 값이 {max(values)} 에서 끊겼습니다 — 이 회사를 빼거나 다른 항목을 골라 주세요.")
    quarters = common_quarters(found)
    if len(quarters) < 5:
        raise EmptyDataError("고른 회사가 모두 이어서 보고한 분기가 5개보다 적습니다 — 상장한 지 얼마 안 됐거나 항목을 건너뛴 회사를 빼 주세요.")
    base, label = quarters[-1], ITEMS[item][0]
    top = {s: {q: values[q] for q in quarters} for s, values in zip(symbols, found)}
    names = {s: NAMES.get(s, s) for s in symbols}
    total = {q: sum(top[s][q] for s in symbols) for q in quarters}
    title = f"{label} ÷ {ITEMS[base_item][0]}" if measure == "ratio" else label
    notes = [title, f"{base}까지, 모든 회사가 보고한 달력 분기"]
    late = list(dict.fromkeys(s for (_, _, s), values in zip(pairs, found) if max(values) == base))
    # 왜 최근 분기가 없는지 — 뒤처진 회사를 밝힌다 (막 끝난 분기를 먼저 낸 회사가 있는 것은 늘 있는 일이라 말하지 않는다)
    if late and base < quarter_after(this_quarter(), -2) and any(max(values) > base for values in found):
        notes.append(f"{', '.join(late)} 의 다음 분기 값이 아직 없음")

    if projection:
        if total[base] <= 0 or total[quarter_after(base, -4)] <= 0:
            raise InvalidParamsError("합계가 적자인 항목은 추정할 수 없습니다 — 추정을 꺼 주세요.")
        out = outlook(names, top, quarters) if measure == "stack" else outlook({"TOTAL": f"{label} 합계"}, {"TOTAL": total}, quarters)
        return {"rows": out["rows"], "metadata": {"note": " · ".join([*notes, out["note"]]), "as_of": base, "refs": []}}

    def shaped(values: dict[str, float], line: str) -> dict[str, float]:
        return by_year(values, is_balance(line)) if period == "annual" else values

    if measure == "stack":
        series = {s: (names[s], shaped(top[s], item)) for s in symbols}
    elif measure == "total":
        series = {"TOTAL": (f"{label} 합계", shaped(total, item))}
    elif measure == "yoy":
        series = {"TOTAL": (f"{label} 전년 대비", growth_from_year_ago(shaped(total, item)))}
    else:
        bottom = shaped({q: sum(values[q] for values in found[len(symbols):]) for q in quarters}, base_item)
        series = {"TOTAL": (title, {p: v / bottom[p] * 100 for p, v in shaped(total, item).items() if bottom[p] > 0})}
    shown = sorted({p for _, values in series.values() for p in values})[-CUSTOM_QUARTERS:]
    if not shown:
        raise EmptyDataError("이 조건으로 계산할 수 있는 기간이 없습니다.")
    unit = "USD" if measure in ("stack", "total") else "%"
    rows = [{"date": quarter_start(p) if "Q" in p else f"{p}-01-01", "period": p, "symbol": s, "name": name, "value": values[p], "unit": unit}
            for p in shown for s, (name, values) in series.items() if p in values]
    return {"rows": rows, "metadata": {"note": " · ".join(notes), "as_of": base, "refs": []}}
