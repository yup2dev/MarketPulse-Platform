"""FRED 도우미 — URL · 선택지 · 시리즈 표 · 관측치 받기 · 응답 → 행.

공식 문서: https://fred.stlouisfed.org/docs/api/fred/series_observations.html · https://fred.stlouisfed.org/docs/api/fred/series.html

    Series 모델            series_ids · observation_params · series_block · to_rows (HTTP 는 모델의 extract 에서)
    지표 · 묶음 · 수익률 곡선  observations (FRED 관측치 요청 — 호출 간격을 지키는 곳은 여기 하나)
                           INDICATORS · indicator_rows / SNAPSHOT_BUNDLES · HISTORY_BUNDLES · bundle_rows / YIELD_CURVE · yield_curve_rows
"""
import asyncio
import weakref
from datetime import date
from typing import Any, Optional

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.common import UpstreamError, add_warning

OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
SERIES_URL = "https://api.stlouisfed.org/fred/series"
SEARCH_URL = "https://api.stlouisfed.org/fred/series/search"
#: 계열 정보는 덧붙이는 것 — 늦거나 실패하면 빼고 간다
SERIES_INFO_TIMEOUT = 5
#: metadata 로 내는 계열 정보 칸
SERIES_INFO_FIELDS = ("title", "units", "frequency", "seasonal_adjustment", "notes")

FREQUENCIES = ["a", "q", "m", "w", "d", "wef", "weth", "wew", "wetu", "wem", "wesu", "wesa", "bwew", "bwem"]
AGGREGATIONS = ["avg", "sum", "eop"]
TRANSFORMS = ["chg", "ch1", "pch", "pc1", "pca", "cch", "cca", "log"]
#: transform 을 주면 값의 단위가 바뀐다 — FRED 문서의 units 설명
TRANSFORM_UNITS = {
    "chg": "Change", "ch1": "Change from Year Ago", "pch": "Percent Change", "pc1": "Percent Change from Year Ago",
    "pca": "Compounded Annual Rate of Change", "cch": "Continuously Compounded Rate of Change",
    "cca": "Continuously Compounded Annual Rate of Change", "log": "Natural Log",
}


def series_ids(query: Any) -> list[str]:
    """'DGS10, DGS2' → ['DGS10', 'DGS2']."""
    return [s.strip() for s in query.symbol.split(",") if s.strip()]


def observation_params(query: Any, series_id: str, api_key: str) -> dict[str, Any]:
    """관측치 요청 파라미터 — 소스 이름으로 (frequency 가 없으면 aggregation_method 는 빼고)."""
    params = {k: v for k, v in query.to_source_params().items() if k != "series_id"}
    if not query.frequency:
        params.pop("aggregation_method", None)
    return {**params, "series_id": series_id, "api_key": api_key, "file_type": "json"}


def info_params(series_id: str, api_key: str) -> dict[str, Any]:
    """계열 정보 요청 파라미터."""
    return {"series_id": series_id, "api_key": api_key, "file_type": "json"}


def series_block(query: Any, series_id: str, observations: Any, info: Any) -> dict[str, Any]:
    """계열 하나 → {"series_id", "rows": 세로형 행, "blanks": 값 없는 날 수, "metadata": 계열 정보}."""
    seriess = (info or {}).get("seriess") if isinstance(info, dict) else None   # 'seriess' 는 FRED 응답 키 그대로
    first = (seriess or [{}])[0] or {}
    name = first.get("title")
    unit = TRANSFORM_UNITS.get(query.transform or "", first.get("units"))
    rows: list[dict[str, Any]] = []
    blanks = 0
    for o in (observations or {}).get("observations") or []:
        try:
            value = float(o["value"])
        except (KeyError, TypeError, ValueError):   # "." = 값 없음
            blanks += 1
            continue
        rows.append({"date": o["date"], "symbol": series_id, "value": value, "name": name, "unit": unit})
    return {"series_id": series_id, "rows": rows, "blanks": blanks,
            "metadata": {k: first.get(k) for k in SERIES_INFO_FIELDS}}


def to_rows(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """계열 블록들 → 요청 순서대로 이은 행 + 계열 정보. 값 없는 날이 있으면 경고."""
    for block in blocks:
        if block["blanks"]:
            add_warning(f"{block['series_id']}: 값이 없는 날짜 {block['blanks']}개")
    return {
        "rows": [row for block in blocks for row in block["rows"]],
        "metadata": {b["series_id"]: b["metadata"] for b in blocks},
    }


# ── 관측치 받기 (지표 · 묶음 · 수익률 곡선 모델이 같이 쓴다) ─────────────
#: FRED 제한 약 120건/분 — 동시 2건, 슬롯마다 0.5초 점유 (≈ 2건/초). 이벤트 루프마다 따로 만든다.
CONCURRENCY = 2
SLOT_SECONDS = 0.5
_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _semaphores.get(loop)
    if sem is None:
        sem = _semaphores[loop] = asyncio.Semaphore(CONCURRENCY)
    return sem


def observation_values(body: Any) -> dict[str, float]:
    """관측치 응답 → {날짜: 값}. 값 없음('.') · 숫자가 아닌 값은 뺀다."""
    out: dict[str, float] = {}
    for o in (body or {}).get("observations") or []:
        try:
            out[o["date"]] = float(o["value"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


async def fred_json(url: str, api_key: str, **params: Any) -> dict[str, Any]:
    """관측치가 아닌 경로(계열 정보 · 검색)의 응답 — 관측치와 같은 호출 간격을 지킨다."""
    async with _semaphore():
        body = await http.amake_json_request(url, params={"api_key": api_key, "file_type": "json", **params}, timeout=30)
        await asyncio.sleep(SLOT_SECONDS)
    if isinstance(body, dict) and body.get("error_message"):
        raise UpstreamError(f"FRED: {body['error_message']}", provider="fred")
    return body or {}


async def observations(series_id: str, api_key: str, **params: Any) -> dict[str, float]:
    """시리즈 하나의 관측치 {날짜: 값}. params 는 FRED 이름 그대로 (observation_start · units · sort_order · limit …, None 은 뺀다)."""
    request = {"series_id": series_id, "api_key": api_key, "file_type": "json",
               **{k: (v.isoformat() if isinstance(v, date) else v) for k, v in params.items() if v is not None}}
    async with _semaphore():
        body = await http.amake_json_request(OBSERVATIONS_URL, params=request, timeout=30)
        await asyncio.sleep(SLOT_SECONDS)   # 슬롯 점유 중 최소 간격
    if isinstance(body, dict) and body.get("error_message"):
        raise UpstreamError(f"FRED {series_id}: {body['error_message']}", provider="fred")
    return observation_values(body)


def range_params(start: Optional[date], end: Optional[date]) -> dict[str, Any]:
    return {"observation_start": start, "observation_end": end}


# ── 지표 모델 — 고른 분류(category)의 시리즈 하나 + FRED 가 계산한 변화 칸 ─────
#: 모델 → categories (분류 → 시리즈) · default · units (칸 → FRED units: chg 변화 · ch1 1년 전 대비 변화 · pch 변화율 · pc1 1년 전 대비 변화율)
INDICATORS: dict[str, dict[str, Any]] = {
    "GdpReal": {
        "categories": {"real_growth": "A191RL1Q225SBEA", "real": "GDPC1", "real_per_capita": "A939RX0Q048SBEA", "nominal": "GDP"},
        "default": "real_growth", "units": {"change_quarter": "pch", "change_year": "pc1"},
    },
    "ConsumerPriceIndex": {
        "categories": {"all_items": "CPIAUCSL", "core": "CPILFESL", "food": "CPIUFDSL", "energy": "CPIENGSL",
                       "shelter": "CUSR0000SAH1", "transportation": "CPITRNSL", "medical": "CPIMEDSL"},
        "default": "all_items", "units": {"change_month": "pch", "change_year": "pc1"},
    },
    "Unemployment": {
        "categories": {"total": "UNRATE", "u6": "U6RATE", "age_16_19": "LNS14000012", "age_20_24": "LNS14000036",
                       "age_25_54": "LNS14000060", "age_55_plus": "LNS14024230"},
        "default": "total", "units": {"change_month": "chg"},
    },
    "InterestRate": {
        "categories": {"federal_funds": "FEDFUNDS", "treasury_3m": "DTB3", "treasury_6m": "DTB6", "treasury_1y": "DGS1",
                       "treasury_2y": "DGS2", "treasury_5y": "DGS5", "treasury_10y": "DGS10", "treasury_30y": "DGS30",
                       "prime_lending": "MPRIME"},
        "default": "federal_funds", "units": {"change": "chg"},
    },
    "Employment": {
        "categories": {"nonfarm_payroll": "PAYEMS", "civilian_employment": "CE16OV", "labor_force": "CLF16OV",
                       "employment_population_ratio": "EMRATIO", "participation_rate": "CIVPART"},
        "default": "nonfarm_payroll", "units": {"change_month": "chg", "change_month_percent": "pch", "change_year": "ch1"},
    },
    "IndustrialProduction": {
        "categories": {"total": "INDPRO", "manufacturing": "IPMAN", "mining": "IPMINE", "utilities": "IPUTIL"},
        "default": "total", "units": {"change_month": "pch", "change_year": "pc1"},
    },
    "ConsumerSentiment": {
        "categories": {"michigan": "UMCSENT"},
        "default": "michigan", "units": {"change_month": "chg", "change_year": "ch1"},
    },
    "HousingStarts": {
        "categories": {"total": "HOUST", "single_family": "HOUST1F", "permits": "PERMIT"},
        "default": "total", "units": {"change_month": "pch", "change_year": "pc1"},
    },
    "RetailSales": {
        "categories": {"total": "RSAFS", "retail_trade": "RSXFS", "excluding_autos": "RSFSXMV", "gasoline_stations": "RSGASS",
                       "food_service": "RSFSDP"},
        "default": "total", "units": {"change_month": "pch", "change_year": "pc1"},
    },
    "NonFarmPayrolls": {
        "categories": {"total": "PAYEMS", "private": "USPRIV", "government": "USGOVT", "manufacturing": "MANEMP"},
        "default": "total", "units": {"change_month": "chg", "change_year": "ch1"},
    },
    "FedBalanceSheet": {
        "categories": {"total_assets": "WALCL", "treasuries": "TREAST", "mbs": "WSHOMCB", "reserves": "WRESBAL"},
        "default": "total_assets", "units": {"change_week": "chg"},
    },
}

#: 변화 칸 설명 (지표 Data 칸)
UNIT_COLUMNS = {
    "change": "직전 관측 대비 변화",
    "change_week": "직전 주 대비 변화",
    "change_month": "직전 달 대비 변화 (%는 변화율 칸)",
    "change_month_percent": "직전 달 대비 변화율 (%)",
    "change_quarter": "직전 분기 대비 변화율 (%)",
    "change_year": "1년 전 대비 변화 (pc1 이면 %)",
}


#: FRED 는 미국 통계 — country 로 받는 표기
US_NAMES = {"us", "usa", "united_states", "united states"}


def us_only(value: Any) -> str:
    """country 검사 — 비우면 US, 미국이 아니면 ValueError (FRED 지표는 미국만)."""
    if value in (None, "") or str(value).strip().lower() in US_NAMES:
        return "US"
    raise ValueError(f"fred 는 미국(US)만 지원합니다: {value}")


def indicator_category(model: str, value: Any) -> str:
    """분류 검사 (소문자) — 없으면 기본."""
    spec = INDICATORS[model]
    category = str(value or spec["default"]).lower()
    if category not in spec["categories"]:
        raise ValueError(f"Invalid category: {value}. Available: {', '.join(spec['categories'])}")
    return category


async def indicator_rows(model: str, category: str, api_key: str, start: Optional[date], end: Optional[date]) -> list[dict[str, Any]]:
    """원 시리즈 + units 칸마다 같은 시리즈를 (동시에) 받아 날짜로 붙인다. 원 시리즈가 실패하면 그대로 올리고, units 칸은 비운다."""
    spec = INDICATORS[model]
    series_id = spec["categories"][category]
    units = spec["units"]
    found = await asyncio.gather(
        observations(series_id, api_key, **range_params(start, end)),
        *(observations(series_id, api_key, units=u, **range_params(start, end)) for u in units.values()),
        return_exceptions=True,
    )
    base, *extras = found
    if isinstance(base, BaseException):
        raise base
    for column, extra in zip(units, extras):
        if isinstance(extra, BaseException):
            add_warning(f"{series_id} {column} 를 받지 못했습니다: {extra}")
    return [
        {"date": d, "value": v, "country": "US", "category": category, "series_id": series_id,
         **{c: (None if isinstance(e, BaseException) else e.get(d)) for c, e in zip(units, extras)}}
        for d, v in sorted(base.items())
    ]


# ── 묶음 모델 — 칸마다 시리즈를 받아 날짜로 합친다 (계산 없음) ───────────────
#: 칸 → FRED 요청 (series_id · units · limit). limit 은 스냅샷(내림차순 최근 N개)에서만 쓴다.
Specs = dict[str, dict[str, Any]]
CPI, GDP_GROWTH = "CPIAUCSL", "A191RL1Q225SBEA"

#: 스냅샷 묶음 — date(기준일) 까지의 최근 관측
SNAPSHOT_BUNDLES: dict[str, Specs] = {
    "KeyEconomicIndicators": {
        "gdp": {"series_id": GDP_GROWTH, "limit": 2}, "unemployment": {"series_id": "UNRATE", "limit": 2},
        "cpi": {"series_id": CPI, "limit": 2}, "fed_funds_rate": {"series_id": "FEDFUNDS", "limit": 2},
        "retail_sales": {"series_id": "RSAFS", "limit": 2}, "consumer_sentiment": {"series_id": "UMCSENT", "limit": 2},
    },
    "EconomicRegime": {
        "gdp_growth": {"series_id": GDP_GROWTH, "limit": 8},
        "industrial_production_yoy": {"series_id": "INDPRO", "units": "pc1", "limit": 8},
        "payrolls_yoy": {"series_id": "PAYEMS", "units": "pc1", "limit": 8},
        "cpi_yoy": {"series_id": CPI, "units": "pc1", "limit": 8},
    },
    "InflationDecomposition": {
        "food": {"series_id": "CPIUFDSL", "limit": 14}, "energy": {"series_id": "CPIENGSL", "limit": 14},
        "core_goods": {"series_id": "CUSR0000SACL1E", "limit": 14}, "shelter": {"series_id": "CUSR0000SAH1", "limit": 14},
        "core_services": {"series_id": "CUSR0000SASL2RS", "limit": 14}, "headline": {"series_id": CPI, "limit": 14},
        "core": {"series_id": "CPILFESL", "limit": 14},
        "sticky_core_cpi_yoy": {"series_id": "CORESTICKM159SFRBATL", "limit": 5},
        "flexible_core_cpi_yoy": {"series_id": "COREFLEXCPIM159SFRBATL", "limit": 5},
        "breakeven_5y": {"series_id": "T5YIE", "limit": 5}, "breakeven_10y": {"series_id": "T10YIE", "limit": 5},
    },
    "LaborMarketIndicators": {
        "unemployment_rate": {"series_id": "UNRATE", "limit": 2}, "u6_rate": {"series_id": "U6RATE", "limit": 1},
        "participation_rate": {"series_id": "CIVPART", "limit": 1}, "nonfarm_payroll": {"series_id": "PAYEMS", "limit": 2},
        "job_openings": {"series_id": "JTSJOL", "limit": 1}, "quits_rate": {"series_id": "JTSQUR", "limit": 1},
        "initial_claims": {"series_id": "ICSA", "limit": 1}, "continuing_claims": {"series_id": "CCSA", "limit": 1},
        "hourly_earnings": {"series_id": "CES0500000003", "limit": 14}, "unit_labor_cost": {"series_id": "ULCNFB", "limit": 1},
        "productivity": {"series_id": "OPHNFB", "limit": 1},
    },
    "FinancialConditions": {
        "nfci": {"series_id": "NFCI", "limit": 1}, "bbb_spread": {"series_id": "BAMLC0A4CBBB", "limit": 1},
        "aaa_spread": {"series_id": "BAMLC0A1CAAA", "limit": 1}, "hy_spread": {"series_id": "BAMLH0A0HYM2", "limit": 1},
        "consumer_credit": {"series_id": "TOTALSL", "limit": 14},
        "credit_card_delinquency": {"series_id": "DRCCLACBS", "limit": 1},
        "loan_delinquency": {"series_id": "DRCLACBS", "limit": 1}, "mortgage_delinquency": {"series_id": "DRSFRMACBS", "limit": 1},
    },
    "MarketSentiment": {
        "vix": {"series_id": "VIXCLS", "limit": 1}, "hy_spread": {"series_id": "BAMLH0A0HYM2", "limit": 1},
        "treasury_10y": {"series_id": "DGS10", "limit": 20},
    },
}
#: 이력 묶음 — start_date ~ end_date 전부
HISTORY_BUNDLES: dict[str, Specs] = {
    "EconomicRegimeHistory": {"gdp_growth": {"series_id": GDP_GROWTH}, "cpi_yoy": {"series_id": CPI, "units": "pc1"}},
    "PhillipsCurve": {"unemployment_rate": {"series_id": "UNRATE"}, "cpi_yoy": {"series_id": CPI, "units": "pc1"}},
    "JobsBreakdown": {"private_payrolls": {"series_id": "USPRIV"}, "government_payrolls": {"series_id": "USGOVT"}},
    "MarketSentimentHistory": {"vix": {"series_id": "VIXCLS"}, "hy_spread": {"series_id": "BAMLH0A0HYM2"}},
    "RealRates": {
        "nominal_5y": {"series_id": "DGS5"}, "nominal_10y": {"series_id": "DGS10"}, "real_5y": {"series_id": "DFII5"},
        "real_10y": {"series_id": "DFII10"}, "breakeven_5y": {"series_id": "T5YIE"}, "breakeven_10y": {"series_id": "T10YIE"},
    },
    "ActivityIndicators": {
        "cfnai": {"series_id": "CFNAI"}, "cfnai_ma3": {"series_id": "CFNAIMA3"}, "cfnai_diffusion": {"series_id": "CFNAIDIFF"},
        "sahm_rule": {"series_id": "SAHMCURRENT"},
    },
    "YieldCurveHistory": {
        "rate_3m": {"series_id": "DTB3"}, "rate_6m": {"series_id": "DTB6"}, "rate_1y": {"series_id": "DGS1"},
        "rate_2y": {"series_id": "DGS2"}, "rate_5y": {"series_id": "DGS5"}, "rate_10y": {"series_id": "DGS10"},
        "rate_30y": {"series_id": "DGS30"},
    },
    "InitialClaims": {"initial_claims": {"series_id": "ICSA"}, "initial_claims_ma4w": {"series_id": "IC4WSA"},
                      "continuing_claims": {"series_id": "CCSA"}},
}
#: 이 칸이 실패하면 묶음 전체가 실패한다 (판정에 꼭 필요한 칸)
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {"EconomicRegime": ("gdp_growth", "cpi_yoy")}


async def bundle_rows(model: str, api_key: str, *, as_of: Optional[date] = None,
                      start: Optional[date] = None, end: Optional[date] = None) -> dict[str, Any]:
    """묶음 하나 → {"rows": [{date, 칸…}] 날짜 오름차순, "metadata": {"missing": {칸: 오류}}}.

    스냅샷은 칸마다 기준일(as_of)까지 내림차순 최근 limit 개, 이력은 기간 전부. 칸 하나가 실패하면 그 칸만 비우고
    경고 · metadata 로 남긴다. 필수 칸이 실패하거나 전부 실패하면 첫 오류를 그대로 올린다.
    """
    snapshot = model in SNAPSHOT_BUNDLES
    specs = SNAPSHOT_BUNDLES[model] if snapshot else HISTORY_BUNDLES[model]
    columns = list(specs)

    def request(spec: dict[str, Any]) -> dict[str, Any]:
        extra = {"units": spec.get("units")}
        if snapshot:
            return {**extra, "sort_order": "desc", "limit": spec.get("limit"), "observation_end": as_of}
        return {**extra, **range_params(start, end)}

    found = await asyncio.gather(*(observations(specs[c]["series_id"], api_key, **request(specs[c])) for c in columns),
                                 return_exceptions=True)
    errors = {c: r for c, r in zip(columns, found) if isinstance(r, BaseException)}
    if errors and (len(errors) == len(columns) or any(c in errors for c in REQUIRED_COLUMNS.get(model, ()))):
        raise next(iter(errors.values()))
    for c, e in errors.items():
        add_warning(f"{c}({specs[c]['series_id']}) 를 받지 못해 비웠습니다: {e}")
    by_date: dict[str, dict[str, Any]] = {}
    for c, values in zip(columns, found):
        if isinstance(values, BaseException):
            continue
        for d, v in values.items():
            by_date.setdefault(d, {})[c] = v
    return {"rows": [{"date": d, **vals} for d, vals in sorted(by_date.items())],
            "metadata": {"missing": {c: str(e) for c, e in errors.items()}}}


# ── 수익률 곡선 — 기준일의 만기별 금리 ─────────────────────────────────
#: 만기 → (만기 연수, 시리즈). 미 재무부 고정 만기(CMT) 일별 수익률
YIELD_CURVE: dict[str, tuple[float, str]] = {
    "1m": (1 / 12, "DGS1MO"), "3m": (0.25, "DGS3MO"), "6m": (0.5, "DGS6MO"), "1y": (1, "DGS1"), "2y": (2, "DGS2"),
    "3y": (3, "DGS3"), "5y": (5, "DGS5"), "7y": (7, "DGS7"), "10y": (10, "DGS10"), "20y": (20, "DGS20"), "30y": (30, "DGS30"),
}


async def yield_curve_rows(api_key: str, as_of: Optional[date]) -> list[dict[str, Any]]:
    """만기마다 기준일까지의 마지막 관측 하나 → [{date, maturity, maturity_years, rate}] 만기 순. 실패한 만기는 빼고 경고."""
    names = list(YIELD_CURVE)
    found = await asyncio.gather(*(observations(YIELD_CURVE[m][1], api_key, sort_order="desc", limit=1, observation_end=as_of)
                                   for m in names), return_exceptions=True)
    rows = []
    for m, values in zip(names, found):
        if isinstance(values, BaseException):
            add_warning(f"{m}({YIELD_CURVE[m][1]}) 를 받지 못했습니다: {values}")
            continue
        for d, v in values.items():
            rows.append({"date": d, "maturity": m, "maturity_years": round(YIELD_CURVE[m][0], 4), "rate": v,
                         "series_id": YIELD_CURVE[m][1]})
    if not rows and any(isinstance(v, BaseException) for v in found):
        raise next(v for v in found if isinstance(v, BaseException))
    return rows
