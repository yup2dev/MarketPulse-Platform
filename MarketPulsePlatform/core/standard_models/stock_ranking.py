"""표준 모델 StockRanking — 기간 등락률 · 거래량 순위.

in_market · rank 는 같은 꼴의 행을 가진 provider 들이 함께 쓰는 거르기 · 정렬 규칙이다 (db 가 쓴다).
"""
from typing import Any, Iterable, Literal, Optional

from pydantic import Field

from MarketPulsePlatform.core.abstract import Data, QueryParams


class StockRankingQueryParams(QueryParams):
    """종목 순위"""

    period: Literal["1d", "1w", "1mo", "3mo", "6mo", "1y"] = Field(default="1d", description="순위 산정 기간")
    market: str = Field(default="all", description="all · domestic(원화 종목) · overseas — provider 가 더 받을 수 있다")
    sort_by: Optional[Literal["gainers", "losers", "volume", "trade_value"]] = Field(
        default=None, description="정렬 — gainers · losers 는 오른(내린) 종목만. 비우면 정렬하지 않는다"
    )
    limit: Optional[int] = Field(default=None, ge=1, description="최대 종목 수")


class StockRankingData(Data):
    stk_cd: str = Field(description="종목 코드")
    stk_nm: Optional[str] = Field(default=None, description="종목명")
    curr: Optional[str] = Field(default=None, description="통화")
    close_price: Optional[float] = Field(default=None, description="종가 (현재가)")
    change_rate: Optional[float] = Field(default=None, description="기간 등락률 (%)")


def in_market(row: dict[str, Any], market: str) -> bool:
    if market == "domestic":
        return row.get("curr") == "KRW"
    if market == "overseas":
        return row.get("curr") != "KRW"
    return True


def rank(rows: Iterable[dict[str, Any]], sort_by: Optional[str]) -> list[dict[str, Any]]:
    """gainers · losers 는 오른 · 내린 종목만 등락률 순, volume · trade_value 는 큰 순."""
    rows = list(rows)
    if sort_by == "gainers":
        return sorted([r for r in rows if (r.get("change_rate") or 0) > 0], key=lambda r: r.get("change_rate") or 0, reverse=True)
    if sort_by == "losers":
        return sorted([r for r in rows if (r.get("change_rate") or 0) < 0], key=lambda r: r.get("change_rate") or 0)
    if sort_by in ("volume", "trade_value"):
        return sorted(rows, key=lambda r: r.get(sort_by) or 0, reverse=True)
    return rows
