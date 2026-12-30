"""CFTC 도우미 — 계약 코드 · Socrata 조회 조건 · 응답 해석 (HTTP 없음).

공식 문서: https://publicreporting.cftc.gov (Traders in Financial Futures · Disaggregated, 선물만)
"""
from datetime import date
from typing import Any

BASE_URL = "https://publicreporting.cftc.gov/resource"
#: 보고서 → (데이터셋, 매수 칸, 매도 칸). financial 은 레버리지 펀드, commodity 는 머니매니저
REPORTS = {
    "financial": ("gpe5-46if", "lev_money_positions_long", "lev_money_positions_short"),
    "commodity": ("72hh-3qpy", "m_money_positions_long_all", "m_money_positions_short_all"),
}
#: 계약 코드 → (이름, 보고서)
CONTRACTS = {
    "13874+": ("S&P 500", "financial"), "20974+": ("나스닥 100", "financial"), "239742": ("러셀 2000", "financial"), "1170E1": ("VIX", "financial"),
    "042601": ("미국채 2년", "financial"), "044601": ("미국채 5년", "financial"), "043602": ("미국채 10년", "financial"),
    "043607": ("미국채 울트라 10년", "financial"), "020601": ("미국채 장기", "financial"), "020604": ("미국채 초장기", "financial"),
    "098662": ("달러 지수", "financial"), "099741": ("유로", "financial"), "097741": ("엔", "financial"), "133741": ("비트코인", "financial"),
    "067651": ("WTI 원유", "commodity"), "023651": ("천연가스", "commodity"), "088691": ("금", "commodity"), "084691": ("은", "commodity"),
    "085692": ("구리", "commodity"), "002602": ("옥수수", "commodity"), "005602": ("대두", "commodity"),
}
MEASURES = {"net": "순포지션", "oi": "미결제약정"}
#: 계열 코드 088691/net → (계약, 값)
SERIES = {f"{code}/{m}": (code, m) for code in CONTRACTS for m in MEASURES}


def report_request(report: str, codes: list[str], start: date, end: date) -> tuple[str, dict[str, Any]]:
    """보고서 하나의 (주소, 파라미터) — 계약 여럿을 한 번에."""
    dataset, long, short = REPORTS[report]
    wanted = ",".join(f"'{c}'" for c in codes)
    return f"{BASE_URL}/{dataset}.json", {
        "$select": f"report_date_as_yyyy_mm_dd as day,cftc_contract_market_code as code,open_interest_all as oi,{long} as longs,{short} as shorts",
        "$where": f"cftc_contract_market_code in ({wanted}) AND report_date_as_yyyy_mm_dd between '{start}' and '{end}'",
        "$order": "day,code", "$limit": 50000}


def series_rows(rows: list[dict[str, Any]], symbol: str) -> list[dict[str, Any]]:
    """보고서 행 → 계열 하나의 Series 행 (매수 · 매도가 빠진 주는 뺀다)."""
    code, measure = SERIES[symbol]
    value = {"net": lambda r: float(r["longs"]) - float(r["shorts"]), "oi": lambda r: float(r["oi"])}[measure]
    return [{"date": r["day"][:10], "symbol": symbol, "name": f"{CONTRACTS[code][0]} {MEASURES[measure]}", "value": value(r), "unit": "계약"}
            for r in rows if r["code"] == code and r.get("longs") is not None and r.get("shorts") is not None]
