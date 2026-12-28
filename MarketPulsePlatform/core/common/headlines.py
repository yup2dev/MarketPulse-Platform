"""숫자에서 헤드라인 뽑기 — '처음으로 1조 달러 넘었다' · '사상 최대' · '2009년 이후 최대' 를 값으로만 정한다.

문장은 사람이 미리 쓰지 않는다 — 데이터가 바뀌면 문장도 바뀐다. '처음' · '사상' 은 넘겨받은 값의 기간 안에서다.
"""
from typing import Optional


def money_text(value: float) -> str:
    """달러 금액 → 우리말 단위. 1.107e12 → '1.1조 달러', 2.304e11 → '2,304억 달러', 1e12 → '1조 달러'."""
    if abs(value) >= 1e12:
        return f"{value / 1e12:.1f}".removesuffix(".0") + "조 달러"
    return f"{value / 1e8:,.0f}억 달러"


def percent_text(value: float) -> str:
    return f"{value:.1f}%"


def new_level(value: float, before: list[float], step: float) -> Optional[float]:
    """value 가 지난 값들이 한 번도 못 넘은 step 단위 고비를 넘었으면 그 고비, 아니면 None. (지난 값이 없으면 판단하지 않는다)"""
    if not before:
        return None
    level = value // step
    return level * step if level > max(before) // step and level > 0 else None


def headline(subject: str, points: list[tuple[str, float]], *, step: float, text=money_text, first: Optional[str] = None) -> str:
    """[(기간 'YYYY…', 값)] 오래된 것부터 → 마지막 값의 헤드라인.

    고비를 처음 넘음(first 를 주면 그 문장) → 사상 최대 → 5년 넘게 만에 최대 → 1년 새 증감 순으로 맞는 첫 문장.
    증감은 분기 값으로 보고 네 칸 앞과 비교한다.
    """
    period, value = points[-1]
    before = [v for _, v in points[:-1]]
    level = new_level(value, before, step)
    if level is not None:
        return first or f"{subject}, 처음으로 {text(level)} 넘었다"
    if before and value > max(before):
        return f"{subject}, {text(value)}로 사상 최대"
    last_higher = next((p for p, v in reversed(points[:-1]) if v >= value), None)
    if last_higher and int(period[:4]) - int(last_higher[:4]) > 5:
        return f"{subject}, {text(value)}로 {last_higher[:4]}년 이후 최대"
    if len(points) > 4 and points[-5][1]:
        change = (value / points[-5][1] - 1) * 100
        return f"{subject} {text(value)}, 1년 새 {abs(change):.0f}% {'늘었다' if change >= 0 else '줄었다'}"
    return f"{subject} {text(value)}"
