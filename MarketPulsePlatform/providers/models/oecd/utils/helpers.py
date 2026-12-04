"""OECD 도우미 — SDMX 데이터 질의 표 · 나라 코드 · CSV 응답 → 행 (HTTP 없음).

OECD Data API (SDMX REST, 키 없음): GET https://sdmx.oecd.org/public/rest/data/{기관},{데이터흐름},{버전}/{키}
    ?startPeriod=YYYY-MM&endPeriod=YYYY-MM&format=csvfilewithlabels
  키 = 차원 값을 '.' 로 잇는다 (빈 칸 = 전부, '+' = 여럿). 응답 CSV 칸: REF_AREA · "Reference area" · TIME_PERIOD · OBS_VALUE · …
  데이터가 없으면 404. 기간 표기: 2026-10 (월) · 2026-Q3 (분기) · 2027 (연)

아래 데이터흐름 · 차원 순서 · 코드 값은 2026-12-02 에 구조 질의(/dataflow/{…}?references=datastructure)와
lastNObservations=1 표본으로 확인했다.
  DSD_PRICES@DF_PRICES_ALL 1.0           REF_AREA.FREQ.METHODOLOGY.MEASURE.UNIT_MEASURE.EXPENDITURE.ADJUSTMENT.TRANSFORMATION
  DSD_LFS@DF_IALFS_UNE_M 1.0             REF_AREA.MEASURE.UNIT_MEASURE.TRANSFORMATION.ADJUSTMENT.SEX.AGE.ACTIVITY.FREQ
  DSD_STES@DF_FINMARK 4.0 · DF_CLI 4.1   REF_AREA.FREQ.MEASURE.UNIT_MEASURE.ACTIVITY.ADJUSTMENT.TRANSFORMATION.TIME_HORIZ.METHODOLOGY
  DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES 1.0  REF_AREA.FREQ.MEASURE.UNIT_MEASURE
  DSD_NAMAIN1@DF_QNA 1.1                 FREQ.ADJUSTMENT.REF_AREA.SECTOR.COUNTERPART_SECTOR.TRANSACTION.INSTR_ASSET.ACTIVITY
                                         .EXPENDITURE.UNIT_MEASURE.PRICE_BASE.TRANSFORMATION.TABLE_IDENTIFIER
  DSD_EO@DF_EO 1.5                       REF_AREA.MEASURE.FREQ
"""
import csv
import io
from datetime import date
from typing import Any, Optional

DATA_URL = "https://sdmx.oecd.org/public/rest/data/{flow}/{key}"
PRICES = "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0"
LFS = "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0"
FINMARK = "OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0"
CLI = "OECD.SDD.STES,DSD_STES@DF_CLI,4.1"
HOUSE = "OECD.ECO.MPD,DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES,1.0"
QNA = "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1"
EO = "OECD.ECO.MAD,DSD_EO@DF_EO,1.5"

#: 모델 → (데이터흐름, 키 틀, 변형 이름 → 키 조각, 기본 변형, 값 단위). 키 틀의 {c} = 나라들, {v} = 변형 조각
DATASETS: dict[str, dict[str, Any]] = {
    "ConsumerPriceIndex": {"flow": PRICES, "key": "{c}.M.N.CPI.{v}._T.N.{t}",
                           "variants": {"yoy": ("PA", "GY"), "mom": ("PC", "G1"), "index": ("IX", "_Z")}, "default": "yoy",
                           "units": {"yoy": "전년 동월 대비 (%)", "mom": "전월 대비 (%)", "index": "지수"}},
    "Unemployment": {"flow": LFS, "key": "{c}.UNE_LF_M.PT_LF_SUB._Z.{v}._T.Y_GE15._Z.M",
                     "variants": {"seasonally_adjusted": "Y", "not_adjusted": "N"}, "default": "seasonally_adjusted",
                     "units": "실업률 (경제활동인구 대비 %, 15세 이상)"},
    "CountryInterestRates": {"flow": FINMARK, "key": "{c}.M.{v}.PA._Z._Z._Z._Z.N",
                             "variants": {"short": "IR3TIB", "long": "IRLT", "immediate": "IRSTCI"}, "default": "short",
                             "units": {"short": "단기 금리 3개월 (%)", "long": "장기 금리 10년 국채 (%)", "immediate": "콜 금리 (%)"}},
    "SharePriceIndex": {"flow": FINMARK, "key": "{c}.M.SHARE.IX._Z._Z._Z._Z.N", "variants": {}, "default": None,
                        "units": "주가 지수 (2015=100)"},
    "CompositeLeadingIndicator": {"flow": CLI, "key": "{c}.M.LI.IX._Z..IX._Z.H", "variants": {}, "default": None,
                                  "units": "경기선행지수 (100 = 장기 추세)", "prefer": ("ADJUSTMENT", ("AA", "NOR"))},
    "HousePriceIndex": {"flow": HOUSE, "key": "{c}.Q.{v}.IX", "variants": {"nominal": "HPI", "real": "RHP"}, "default": "nominal",
                        "units": {"nominal": "명목 주택 가격 지수", "real": "실질 주택 가격 지수"}},
    "GdpReal": {"flow": QNA, "key": "Q.Y.{c}.S1.S1.B1GQ._Z._Z._Z.XDC.LR.LA.T0102", "variants": {}, "default": None,
                "units": "실질 GDP (자국 통화, 연쇄 가격, 연율 수준)"},
    "GdpNominal": {"flow": QNA, "key": "Q.Y.{c}.S1.S1.B1GQ._Z._Z._Z.XDC.V.LA.T0102", "variants": {}, "default": None,
                   "units": "명목 GDP (자국 통화, 연율 수준)"},
    "GdpForecast": {"flow": EO, "key": "{c}.GDPV_ANNPCT.A", "variants": {}, "default": None,
                    "units": "실질 GDP 성장률 (%, Economic Outlook — 전망 연도 포함)"},
}

#: 자주 쓰는 이름 → ISO3 (그 밖은 ISO3 코드를 그대로)
COUNTRY_NAMES = {
    "us": "USA", "usa": "USA", "united_states": "USA", "korea": "KOR", "south_korea": "KOR", "japan": "JPN", "china": "CHN",
    "germany": "DEU", "france": "FRA", "united_kingdom": "GBR", "uk": "GBR", "italy": "ITA", "canada": "CAN",
    "australia": "AUS", "india": "IND", "brazil": "BRA", "mexico": "MEX", "spain": "ESP", "euro_area": "EA20",
    "oecd": "OECD", "g7": "G7", "g20": "G20",
}
DEFAULT_COUNTRY = "USA"


def countries(value: Any) -> list[str]:
    """'korea, USA' → ['KOR', 'USA'] (이름은 ISO3 로, 비우면 USA)."""
    raw = [c.strip() for c in str(value or DEFAULT_COUNTRY).replace("+", ",").split(",") if c.strip()]
    out = []
    for c in raw:
        code = COUNTRY_NAMES.get(c.lower().replace(" ", "_"), c.upper())
        if not code.replace("_", "").isalnum() or len(code) > 6:
            raise ValueError(f"나라 코드가 이상합니다: {c}")
        out.append(code)
    return out


def variant(model: str, value: Any) -> Optional[str]:
    spec = DATASETS[model]
    if not spec["variants"]:
        return None
    v = str(value or spec["default"]).lower()
    if v not in spec["variants"]:
        raise ValueError(f"Invalid {model} 변형: {value}. Available: {', '.join(spec['variants'])}")
    return v


def data_url(model: str, codes: list[str], chosen: Optional[str]) -> str:
    spec = DATASETS[model]
    piece = spec["variants"].get(chosen) if chosen else None
    v, t = (piece if isinstance(piece, tuple) else (piece, None)) if piece else (None, None)
    key = spec["key"].format(c="+".join(codes), v=v or "", t=t or "")
    return DATA_URL.format(flow=spec["flow"], key=key)


def period_param(d: Optional[date], model: str) -> Optional[str]:
    """날짜 → startPeriod/endPeriod (연간 데이터는 YYYY, 분기는 YYYY-Qn, 월은 YYYY-MM)."""
    if d is None:
        return None
    key = DATASETS[model]["key"]
    if key.endswith(".A"):
        return str(d.year)
    if key.startswith("Q.") or ".Q." in key:
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    return d.strftime("%Y-%m")


def period_date(text: str) -> Optional[str]:
    t = (text or "").strip()
    if len(t) == 7 and t[4] == "-" and t[5:].isdigit():
        return f"{t}-01"
    if len(t) == 7 and t[5] == "Q":
        return f"{t[:4]}-{(int(t[6]) - 1) * 3 + 1:02d}-01"
    if len(t) == 4 and t.isdigit():
        return f"{t}-01-01"
    if len(t) == 10:
        return t
    return None


def csv_rows(model: str, text: str, unit: Optional[str]) -> list[dict[str, Any]]:
    """csvfilewithlabels → [{date, country, value, country_name, unit}] 나라 · 날짜 순. prefer 가 있으면 그 차원 값을 앞 순위로 하나만."""
    rows = list(csv.DictReader(io.StringIO(text or "")))
    prefer = DATASETS[model].get("prefer")
    if prefer and rows:
        dim, order = prefer
        present = {r.get(dim) for r in rows}
        best = next((o for o in order if o in present), None)
        if best:
            rows = [r for r in rows if r.get(dim) == best]
    out = []
    for r in rows:
        day = period_date(r.get("TIME_PERIOD", ""))
        try:
            value = float(r.get("OBS_VALUE") or "")
        except ValueError:
            continue
        if day:
            out.append({"date": day, "country": r.get("REF_AREA"), "value": value, "country_name": r.get("Reference area"),
                        "unit": unit})
    return sorted(out, key=lambda r: (r["country"] or "", r["date"]))


def unit_of(model: str, chosen: Optional[str]) -> Optional[str]:
    units = DATASETS[model]["units"]
    return units.get(chosen) if isinstance(units, dict) else units
