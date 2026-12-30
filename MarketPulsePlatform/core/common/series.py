"""계열 코드 · 기간 도우미 — 정해진 코드 목록에서 고르는 시계열(Series) provider 들이 같이 쓴다."""
from datetime import date
from typing import Any, Iterable, Optional


def split_known(value: Any, known: Iterable[str]) -> list[str]:
    """'sofr, EFFR' → ['SOFR', 'EFFR'] — 중복은 빼고 순서는 그대로. 비었거나 모르는 코드면 ValueError (대소문자는 가리지 않는다)."""
    names = {k.upper(): k for k in known}
    asked = list(dict.fromkeys(s.strip().upper() for s in str(value or "").split(",") if s.strip()))
    if not asked:
        raise ValueError("symbol 이 비었습니다")
    unknown = [s for s in asked if s not in names]
    if unknown:
        raise ValueError(f"모르는 계열: {', '.join(unknown)}. 가능: {', '.join(names.values())}")
    return [names[s] for s in asked]


def in_range(day: str, start: Optional[date], end: Optional[date]) -> bool:
    """'2026-12-30…' 이 start ~ end 안인가 (빈 쪽은 열려 있다)."""
    return (start is None or day[:10] >= start.isoformat()) and (end is None or day[:10] <= end.isoformat())
