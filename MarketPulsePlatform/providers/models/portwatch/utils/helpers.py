"""PortWatch 도우미 — 해상 통로 코드 · ArcGIS 조회 조건 · 응답 해석 (HTTP 없음).

원문: https://portwatch.imf.org (Daily Chokepoints Data — 배의 위치 신호로 센 통항 척수)
"""
from datetime import date
from typing import Any

from MarketPulsePlatform.core.common import UpstreamError

QUERY_URL = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query"
PAGE_SIZE = 1000
#: 통로 코드 → (이름, 원문 이름)
PASSAGES = {
    "SUEZ": ("수에즈", "Suez Canal"), "MANDEB": ("바브엘만데브", "Bab el-Mandeb Strait"), "CAPE": ("희망봉", "Cape of Good Hope"),
    "HORMUZ": ("호르무즈", "Strait of Hormuz"), "PANAMA": ("파나마", "Panama Canal"), "MALACCA": ("말라카", "Malacca Strait"),
}
#: 배 종류 → (이름, 응답 칸)
SHIPS = {"all": ("", "n_total"), "tanker": (" 유조선", "n_tanker"), "container": (" 컨테이너선", "n_container")}
#: 계열 코드 HORMUZ · HORMUZ/tanker → (통로, 배 종류)
SERIES = {code if ship == "all" else f"{code}/{ship}": (code, ship) for code in PASSAGES for ship in SHIPS}


def page_params(symbols: list[str], start: date, end: date, offset: int) -> dict[str, Any]:
    """조회 조건 한 쪽."""
    names = ",".join(f"'{n}'" for n in dict.fromkeys(PASSAGES[SERIES[s][0]][1] for s in symbols))
    return {"where": f"portname IN ({names}) AND date >= DATE '{start}' AND date <= DATE '{end}'",
            "outFields": ",".join(["date", "portname", *(field for _, field in SHIPS.values())]), "orderByFields": "date,portname",
            "resultOffset": offset, "resultRecordCount": PAGE_SIZE, "returnGeometry": "false", "f": "json"}


def page_rows(response: dict[str, Any]) -> list[dict[str, Any]]:
    """응답 한 쪽 → 원본 행. ArcGIS 는 오류도 200 으로 준다."""
    if "features" not in response:
        raise UpstreamError(f"PortWatch 오류: {(response.get('error') or {}).get('message')}", provider="portwatch")
    return [f["attributes"] for f in response["features"]]


def series_rows(rows: list[dict[str, Any]], symbols: list[str]) -> list[dict[str, Any]]:
    """원본 행 → Series 행 (요청한 순서)."""
    out = []
    for s in symbols:
        (name, port), (kind, field) = PASSAGES[SERIES[s][0]], SHIPS[SERIES[s][1]]
        out += [{"date": r["date"], "symbol": s, "name": name + kind, "value": r[field], "unit": "척"}
                for r in rows if r["portname"] == port and r[field] is not None]
    return out
