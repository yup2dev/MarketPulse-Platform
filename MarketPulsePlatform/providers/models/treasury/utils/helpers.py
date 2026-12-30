"""미 재무부 도우미 — FiscalData · TreasuryDirect 응답 해석 (HTTP 없음).

공식 문서: https://fiscaldata.treasury.gov/api-documentation/ · https://www.treasurydirect.gov/webapis/webapisecurities.htm
"""
from datetime import date
from typing import Any, Optional

from MarketPulsePlatform.core.common import UpstreamError

FISCAL_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting"
RECENT_URL = "https://www.treasurydirect.gov/TA_WS/securities/auctioned"
PAGE_SIZE = 10000
#: FiscalData 의 입찰은 두 달쯤 늦다 — 이만큼은 TreasuryDirect 로 메운다
RECENT_DAYS = 120
SERIES = {"TGA": "재무부 현금"}
#: 마감 잔액이 적힌 계정 이름 — 두 번 바뀌었다
CASH_ACCOUNTS = {"Federal Reserve Account", "Treasury General Account (TGA)", "Treasury General Account (TGA) Closing Balance"}
TENORS = (2, 3, 5, 7, 10, 20, 30)
#: 입찰 칸 → (FiscalData 이름, TreasuryDirect 이름)
AUCTION_FIELDS = {
    "cusip": ("cusip", "cusip"), "date": ("auction_date", "competitiveAuctionCloseDate"), "term": ("security_term", "securityTerm"),
    "reopening": ("reopening", "reopening"), "offering": ("offering_amt", "offeringAmount"), "high_yield": ("high_yield", "highYield"),
    "bid_to_cover": ("bid_to_cover_ratio", "bidToCoverRatio"), "accepted": ("comp_accepted", "subtotalCompetitiveParAwardedInsideOfOfferingAmount"),
    "dealer": ("primary_dealer_accepted", "primaryDealersCompetitiveParAwarded"), "direct": ("direct_bidder_accepted", "directBiddersCompetitiveParAwarded"),
    "indirect": ("indirect_bidder_accepted", "indirectBiddersCompetitiveParAwarded"),
    "inflation": ("inflation_index_security", "inflationProtected"), "floating": ("floating_rate", "floatingRate"),
}


def to_float(value: Any) -> Optional[float]:
    """'2.47' → 2.47. 빈 값 · 'null' 은 None."""
    return None if value in (None, "", "null") else float(str(value).replace(",", ""))


def cash_params(start: date, end: date) -> dict[str, Any]:
    """현금 잔액 조회 조건. 계정 이름으로는 거르지 않는다 — 이름의 괄호 때문에 in: 필터가 일부를 조용히 빠뜨린다."""
    return {"fields": "record_date,account_type,open_today_bal,close_today_bal",
            "filter": f"record_date:gte:{start},record_date:lte:{end}", "sort": "record_date", "page[size]": PAGE_SIZE}


def auction_params(start: date) -> dict[str, Any]:
    return {"filter": f"security_type:in:(Note,Bond),auction_date:gte:{start}", "sort": "auction_date", "page[size]": PAGE_SIZE}


def full_page(response: dict[str, Any]) -> list[dict[str, Any]]:
    """FiscalData 응답 → 행. 한 쪽에 다 안 들어왔으면 오류 — 일부만 받고 넘어가지 않는다."""
    rows, total = response["data"], response["meta"]["total-count"]
    if total > len(rows):
        raise UpstreamError(f"재무부 응답이 한 쪽을 넘었습니다 ({len(rows)}/{total}) — 기간을 줄여 주세요.", provider="treasury")
    return rows


def cash_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """현금 잔액 → Series 행 (백만 달러 → 달러). 2022-04 부터는 마감 잔액이 open_today_bal 칸에 온다."""
    out = []
    for r in rows:
        value = to_float(r["close_today_bal"])
        value = to_float(r["open_today_bal"]) if value is None else value
        if r["account_type"] in CASH_ACCOUNTS and value is not None:
            out.append({"date": r["record_date"], "symbol": "TGA", "name": SERIES["TGA"], "value": value * 1e6, "unit": "USD"})
    return out


def tenor(term: str) -> str:
    """'9-Year 10-Month'(추가 발행) → '10Y' — 표준 만기로 올려 맞춘다."""
    parts = {unit: int(n) for n, unit in (p.split("-") for p in term.split())}
    years = parts.get("Year", 0) + parts.get("Month", 0) / 12
    return f"{next(y for y in TENORS if years <= y + 0.01)}Y"


def auction_row(raw: dict[str, Any], source: int) -> Optional[dict[str, Any]]:
    """입찰 하나 (source 0 = FiscalData, 1 = TreasuryDirect). 물가연동채 · 변동금리채 · 아직 결과가 없는 입찰은 None."""
    r = {k: raw.get(names[source]) for k, names in AUCTION_FIELDS.items()}
    cover, accepted = to_float(r["bid_to_cover"]), to_float(r["accepted"])
    if "Yes" in (r["inflation"], r["floating"]) or not cover or not accepted:
        return None
    return {"date": r["date"][:10], "cusip": r["cusip"], "term": tenor(r["term"]), "reopening": r["reopening"] == "Yes",
            "offering": to_float(r["offering"]), "high_yield": to_float(r["high_yield"]), "bid_to_cover": cover,
            **{f"{k}_pct": (to_float(r[k]) or 0) / accepted * 100 for k in ("dealer", "direct", "indirect")}}


def merge_auctions(old: list[dict[str, Any]], recent: list[dict[str, Any]], start: date, end: date) -> list[dict[str, Any]]:
    """두 소스를 (CUSIP, 입찰일)로 합쳐 최근 것부터 — 겹치면 TreasuryDirect 를 쓴다."""
    found = {(r["cusip"], r["date"]): r for source, rows in ((0, old), (1, recent)) for raw in rows if (r := auction_row(raw, source))}
    rows = [r for r in found.values() if start.isoformat() <= r["date"] <= end.isoformat()]
    return sorted(rows, key=lambda r: (r["date"], r["cusip"]), reverse=True)
