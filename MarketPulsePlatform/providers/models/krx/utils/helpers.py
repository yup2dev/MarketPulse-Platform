"""KRX 도우미 — 종목 목록 소스(KIND · Naver ETF) URL · 행 만들기, 채권 상품명 해석 (HTTP 없음).

  KIND 상장법인목록  http://kind.krx.co.kr/corpgeneral/corpList.do
  Naver ETF 목록     https://finance.naver.com/api/sise/etfItemList.nhn
"""
import re
from io import StringIO
from typing import Any, Optional

MARKETS = {"KOSPI": "stockMkt", "KOSDAQ": "kosdaqMkt"}   # market → KIND marketType
KIND_URL = "http://kind.krx.co.kr/corpgeneral/corpList.do"
NAVER_ETF_URL = "https://finance.naver.com/api/sise/etfItemList.nhn"
USER_AGENT = "Mozilla/5.0 (compatible; MarketPulse/1.0)"


# ── 종목 목록 ────────────────────────────────────────────
def krx_row(code: str, name: str, asset_type: str, exchange: str, sector: Optional[str] = None) -> dict[str, Any]:
    """KRX 행 — 국내 · 원화 · 활성."""
    return {"ticker_cd": code, "ticker_nm": name or code, "asset_type": asset_type, "exchange": exchange,
            "sector": sector, "country": "KR", "curr": "KRW", "is_active": True}


def etf_rows(body: Any) -> list[dict[str, Any]]:
    """Naver etfItemList 응답 → ETF 행."""
    items = ((body or {}).get("result") or {}).get("etfItemList") or []
    return [
        krx_row(str(it.get("itemcode", "")).strip(), str(it.get("itemname", "")).strip(), "etf", "KRX_ETF")
        for it in items
        if it.get("itemcode") and it.get("itemname")
    ]


def parse_kind(html: str, market: str) -> list[dict[str, Any]]:
    """KIND 상장법인목록(HTML 표) → 종목 행 (pandas · lxml 필요 — 워커 스레드에서)."""
    import pandas as pd  # KIND 를 부를 때만 필요하다

    frame = pd.read_html(StringIO(html))[0]
    out = []
    for _, r in frame.iterrows():
        code = str(r.get("종목코드", "")).strip().zfill(6)
        name = str(r.get("회사명", "")).strip()
        if not code.strip("0") or not name:
            continue
        sector = r.get("업종")
        out.append(krx_row(code, name, "stock", market, None if sector is None or str(sector) == "nan" else str(sector).strip()))
    return out


# ── 채권 벤치마크 ─────────────────────────────────────────
def classify(name: str) -> str:
    """상품명 → 채권 종류."""
    if "국고" in name or "국채" in name:
        return "treasury"
    if "회사" in name:
        return "corporate"
    if "통안" in name:
        return "msb"
    if "CD" in name.upper():
        return "cd"
    if "콜" in name:
        return "call"
    return "other"


def maturity(name: str) -> Optional[str]:
    """상품명 → 만기 ('국고채 3년' → '3Y')."""
    for pattern, unit in ((r"(\d+)\s*년", "Y"), (r"(\d+)\s*일", "D"), (r"(\d+)\s*개?월", "M")):
        m = re.search(pattern, name)
        if m:
            return f"{m.group(1)}{unit}"
    return None


def slug(name: str) -> str:
    """상품명 → ticker_cd ('국고채 3년' → 'KR_국고채_3년')."""
    s = re.sub(r"\s+", "_", name.strip())
    return "KR_" + re.sub(r"[^0-9A-Za-z가-힣_]", "", s)


def benchmark_rows(frame: Any) -> list[dict[str, Any]]:
    """pykrx 장외 채권 수익률 표 → 마지막(최신) 행을 상품 · 만기별 1행으로."""
    if frame is None or len(frame) == 0:
        return []
    out = []
    for col, val in frame.iloc[-1].items():   # 열 = 상품 · 만기
        name = str(col).strip()
        if not name:
            continue
        try:
            rate: Optional[float] = float(val)
        except (TypeError, ValueError):
            rate = None
        out.append({"ticker_cd": slug(name), "ticker_nm": name, "bond_type": classify(name), "maturity": maturity(name),
                    "yield_rate": rate, "country": "KR", "curr": "KRW"})
    return out
