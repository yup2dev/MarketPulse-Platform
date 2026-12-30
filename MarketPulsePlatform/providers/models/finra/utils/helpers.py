"""FINRA 도우미 — 마진 통계 엑셀을 표준 라이브러리로 읽는다 (HTTP 없음).

원문: https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics
"""
import io
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

from MarketPulsePlatform.core.common import UpstreamError

FILE_URL = "https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
#: 계열 코드 → (이름, 엑셀 머리글)
SERIES = {
    "MARGIN_DEBT": ("마진부채", "Debit Balances in Customers' Securities Margin Accounts"),
    "CASH_CREDIT": ("현금 계좌 예탁금", "Free Credit Balances in Customers' Cash Accounts"),
    "MARGIN_CREDIT": ("마진 계좌 예탁금", "Free Credit Balances in Customers' Securities Margin Accounts"),
}


def sheet_rows(content: bytes) -> list[dict[str, str]]:
    """xlsx 첫 시트 → [{머리글: 글자}] — 칸 위치(B12)로 맞춘다. 빈 칸은 빠진다."""
    try:
        sheet = ET.fromstring(zipfile.ZipFile(io.BytesIO(content)).read("xl/worksheets/sheet1.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise UpstreamError("FINRA 파일 형식이 바뀌었습니다.", provider="finra") from exc
    table = [{c.get("r", "").rstrip("0123456789"): "".join(c.itertext()) for c in row.iter(NS + "c")} for row in sheet.iter(NS + "row")]
    head = table[0] if table else {}
    return [{head[k]: v for k, v in row.items() if k in head} for row in table[1:]]


def series_rows(rows: list[dict[str, str]], symbols: list[str]) -> list[dict[str, Any]]:
    """표 → Series 행. 원문은 백만 달러라 달러로 바꾼다."""
    missing = [SERIES[s][1] for s in symbols if not any(SERIES[s][1] in r for r in rows)]
    if missing:
        raise UpstreamError(f"FINRA 표에 없는 칸: {', '.join(missing)}", provider="finra")
    return [{"date": f"{r['Year-Month']}-01", "symbol": s, "name": SERIES[s][0], "value": float(r[SERIES[s][1]].replace(",", "")) * 1e6, "unit": "USD"}
            for s in symbols for r in reversed(rows) if r.get("Year-Month") and r.get(SERIES[s][1])]
