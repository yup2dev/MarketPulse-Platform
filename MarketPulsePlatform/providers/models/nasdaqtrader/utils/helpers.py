"""NASDAQ Trader 도우미 — Symbol Directory 파일 URL · 파싱 · 행 만들기 (HTTP 없음).

공식: https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs (필드 정의)
  nasdaqlisted.txt  NASDAQ 상장 — Symbol | Security Name | Market Category | Test Issue | Financial Status | Round Lot Size | ETF | NextShares
  otherlisted.txt   그 밖(NYSE · NYSE American · ARCA · BATS · IEX) — ACT Symbol | Security Name | Exchange | CQS Symbol | ETF | Round Lot Size | Test Issue | NASDAQ Symbol
  파이프(|) 구분, 마지막 줄은 'File Creation Time: …'
"""
from typing import Any

BASE_URL = "https://www.nasdaqtrader.com/dynamic/SymDir"
NASDAQ_LISTED_URL = f"{BASE_URL}/nasdaqlisted.txt"
OTHER_LISTED_URL = f"{BASE_URL}/otherlisted.txt"
USER_AGENT = "Mozilla/5.0 (compatible; MarketPulse/1.0)"

#: otherlisted.txt Exchange 코드 → 거래소 이름
EXCHANGES = {"A": "NYSE MKT", "N": "NYSE", "P": "NYSE ARCA", "Z": "BATS", "V": "IEX"}
#: market 파라미터 → otherlisted Exchange 코드 (NASDAQ 은 nasdaqlisted.txt 에서)
MARKET_CODES = {"NYSE": "N", "NYSE_ARCA": "P", "NYSE_AMERICAN": "A", "CBOE_BZX": "Z", "IEX": "V"}
MARKETS = ["NASDAQ", *MARKET_CODES]


def parse_directory(text: str) -> list[dict[str, str]]:
    """파이프 구분 파일 → dict 목록 (머리줄 기준, 꼬리 'File Creation Time' 줄 · 칸 수가 다른 줄은 뺀다)."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return []
    header = lines[0].split("|")
    rows = []
    for line in lines[1:]:
        if line.startswith("File Creation Time"):
            continue
        cells = line.split("|")
        if len(cells) == len(header):
            rows.append(dict(zip(header, cells)))
    return rows


def listing_rows(rows: list[dict[str, str]], market: str, etf: bool) -> list[dict[str, Any]]:
    """디렉터리 행 → StockList 행. 시험 종목은 빼고 ETF 여부 · 거래소로 거른다."""
    code = MARKET_CODES.get(market)
    out = []
    for r in rows:
        if r.get("Test Issue") == "Y" or (r.get("ETF") == "Y") != etf:
            continue
        if market == "NASDAQ":
            symbol, exchange = r.get("Symbol", ""), "NASDAQ"
        else:
            if r.get("Exchange") != code:
                continue
            symbol, exchange = r.get("ACT Symbol") or r.get("CQS Symbol", ""), EXCHANGES.get(code or "", market)
        symbol = symbol.strip()
        if not symbol:
            continue
        name = (r.get("Security Name") or "").strip()
        out.append({"ticker_cd": symbol, "ticker_nm": name or symbol, "asset_type": "etf" if etf else "stock",
                    "exchange": exchange, "country": "US", "curr": "USD", "is_active": True})
    return out
