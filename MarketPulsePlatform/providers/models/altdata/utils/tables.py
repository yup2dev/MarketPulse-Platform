"""대안 데이터 표 도우미 — 선물 포지션 · 국채 입찰 · 데이터셋 목록의 행."""
from collections import defaultdict
from datetime import date
from typing import Any

from MarketPulsePlatform.core.common import EmptyDataError
from MarketPulsePlatform.providers.models.altdata.utils.helpers import fetch, observations, percentile

#: 포지션 표 — 코드: (이름, 묶음)
CONTRACTS = {
    "13874+": ("S&P 500", "주식"), "20974+": ("나스닥 100", "주식"), "239742": ("러셀 2000", "주식"), "1170E1": ("VIX", "주식"),
    "042601": ("미국채 2년", "금리"), "044601": ("미국채 5년", "금리"), "043602": ("미국채 10년", "금리"), "020604": ("미국채 초장기", "금리"),
    "098662": ("달러 지수", "통화"), "099741": ("유로", "통화"), "097741": ("엔", "통화"), "133741": ("비트코인", "통화"),
    "067651": ("WTI 원유", "원자재"), "023651": ("천연가스", "원자재"), "088691": ("금", "원자재"), "084691": ("은", "원자재"),
    "085692": ("구리", "원자재"), "002602": ("옥수수", "원자재"), "005602": ("대두", "원자재"),
}
#: 3년치 주간 보고
PERCENTILE_WEEKS = 156
#: 응찰률을 견줄 같은 만기의 직전 입찰 수
PAST_AUCTIONS = 6


def positioning_rows() -> list[dict[str, Any]]:
    """계약마다 최근 주의 순포지션 · 한 주 변화 · 미결제약정 대비 · 최근 3년 안에서의 자리."""
    values = observations("positioning")
    out = []
    for code, (name, group) in CONTRACTS.items():
        net, oi = values.get(f"{code}/net"), values.get(f"{code}/oi", {})
        if not net:
            continue
        days = list(net)
        share = [net[d] / oi[d] * 100 for d in days if oi.get(d)]
        last = days[-1]
        out.append({"symbol": code, "name": name, "group": group, "date": last, "net": net[last],
                    "change": net[last] - net[days[-2]] if len(days) > 1 else None,
                    "net_pct_oi": share[-1] if oi.get(last) else None,
                    "percentile": percentile(share[-PERCENTILE_WEEKS:], share[-1]) if oi.get(last) else None})
    return out


def auction_rows(limit: int) -> list[dict[str, Any]]:
    """최근 입찰부터 — 응찰률은 같은 만기의 직전 여섯 번 평균과 견준다."""
    rows = fetch("SELECT * FROM auction ORDER BY date, cusip")
    if not rows:
        raise EmptyDataError("모아 둔 국채 입찰이 없습니다.")
    past: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        before = past[r["term"]][-PAST_AUCTIONS:]
        r["cover_vs_avg"] = round(r["bid_to_cover"] - sum(before) / len(before), 2) if len(before) == PAST_AUCTIONS else None
        past[r["term"]].append(r["bid_to_cover"])
        r["reopening"] = bool(r["reopening"])
    return rows[::-1][:limit]


def catalog_rows() -> list[dict[str, Any]]:
    """데이터셋 목록 — 화면에서 어떤 이야기 때문에 모았는지(topic)와 함께. 예상치가 든 데이터셋의 기준일은 오늘까지만."""
    rows = fetch("SELECT * FROM dataset ORDER BY rowid")
    today = date.today().isoformat()
    for r in rows:
        r["data_as_of"] = min(r.pop("last_date") or today, today) if r["rows"] else None
    return rows
