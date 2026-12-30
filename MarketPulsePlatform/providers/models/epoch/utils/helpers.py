"""Epoch AI 도우미 — 데이터센터 CSV 두 개를 잇는다 (HTTP 없음).

원문: https://epoch.ai/data/data-centers (CC BY — 화면에 출처를 적는다)
"""
import csv
import io
from typing import Any, Optional

SITES_URL = "https://epoch.ai/data/data_centers/data_centers.csv"
TIMELINES_URL = "https://epoch.ai/data/data_centers/data_center_timelines.csv"


def owner_name(text: str) -> Optional[str]:
    """'Meta #confident, Blue Owl #likely' → 'Meta' — 첫 회사만, 확신 정도 표시는 뗀다."""
    return text.split(",")[0].split("#")[0].strip() or None


def datacenter_rows(sites: str, timelines: str) -> list[dict[str, Any]]:
    """시설 목록 + 연표 → 시설마다 날짜별 전력 (전력이 빈 줄은 뺀다)."""
    info = {r["Name"]: r for r in csv.DictReader(io.StringIO(sites))}
    out = []
    for r in csv.DictReader(io.StringIO(timelines)):
        site = info.get(r["Data center"], {})
        if r["Power (MW)"]:
            out.append({"date": r["Date"], "name": r["Data center"], "owner": owner_name(site.get("Owner", "")),
                        "country": site.get("Country") or None, "power_mw": float(r["Power (MW)"])})
    return out
