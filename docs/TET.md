# TET 구조 — transform_query · extract_data · transform_data

OpenBB Platform 의 provider 구조(**TET: Transform → Extract → Transform**)를 그대로 따른다. 코드는 새로 썼고, 구조 · 이름 · 각 단계의 책임만 같다.
이 문서는 각 단계가 **무엇을 받고 · 무엇을 하고 · 어떤 꼴로 내보내는지**를 정한다. 예시 값은 FRED(`providers/models/fred/series.py`)를 실제로 돌린 값이다.

---

## 1. 한눈에

```
요청 params (dict, 문자열)
   │
   ▼  ① transform_query(params)                       ── 파라미터를 '모델'로
<P><Model>QueryParams  (검증 · 기본값 · 정규화가 끝난 객체)
   │
   ▼  ② extract_data(query, credentials) / aextract_data(…)   ── 소스에서 받아 '행'까지
행 list[dict] (model_validate 에 바로 넣을 꼴 — 나누기 · 합치기 · 정렬 · 계산이 끝난 것)
   │
   ▼  ③ transform_data(query, data)                   ── 행을 Data 모델로 검증만
list[<P><Model>Data]   또는   MetaResult(result=list[…], metadata={…})
   │
   ▼  QueryExecutor 가 봉투에 담는다
MpResponse {id, results, provider, warnings, chart, extra}
```

| 단계 | 메서드 | 입력 | 출력 | 실패하면 |
|---|---|---|---|---|
| ① T | `transform_query` | `params: dict[str, Any]` | `<P><Model>QueryParams` | 422 `invalid_params` |
| ② E | `extract_data` (동기) · `aextract_data` (비동기) | `query`, `credentials`, `**kwargs` | 행 `list[dict]` — metadata 가 있으면 `{"rows": list[dict], "metadata": dict}` | 424 키 없음 · 401 키 거부 · 429 · 502 소스 오류 |
| ③ T | `transform_data` | `query`, `data` (② 의 출력) | `list[<P><Model>Data]` — metadata 가 있으면 `MetaResult` | 500 `processing_error` (행이 모델과 안 맞음) |

세 단계는 **fetcher 마다 직접 `@staticmethod` 로 쓴다** (`tests/test_conventions.py` 가 지킨다). 베이스 클래스의 기본 구현에 기대지 않는다 — 한 파일에서 흐름이 다 보여야 한다.
**가공은 ② 에서 끝낸다. ③ 은 검증만 한다** — 단계는 이 셋뿐이다 (따로 '계산' 단계를 두지 않는다).

---

## 2. 모델 — 단계 사이를 오가는 꼴

```
core/standard_models/<모델>.py     표준 모델 — provider 와 무관한 공통 칸 (화면이 기대하는 꼴)
        ▲ 상속
providers/models/<provider>/<모델>.py            provider 모델 — 표준 + 소스 전용 칸 · 이름 잇기
```

**표준 모델 = 어느 provider 가 선택돼도 공통으로 갖는 칸.**
- 한 provider 만 주는 칸은 그 provider 의 Data 에 둔다 — 화면은 표준 칸만 믿고, provider 를 바꿔도 깨지지 않는다.
  | 표준 | 공통 칸 | provider 에만 |
  |---|---|---|
  | `stock_list` (krx · db) | ticker_cd · ticker_nm · asset_type · exchange · country · curr · sector · is_active | db: `industry` |
  | `stock_ranking` (db · kis) | stk_cd · stk_nm · curr · close_price · change_rate | db: `sector` / kis: `volume` · `trade_value` |
  | `series` (fred · ecos · kosis · finra · ofr · portwatch · nyfed · treasury · cftc, finmind `MonthlyRevenue`, defillama `StablecoinSupply`) | date · symbol · value · name · unit | ecos: `stat_name` / kosis: `item_id` · `item_name` · `category_id` · `category_name` · `category2_*` |
  | `price_history` (yahoo) | date · open · high · low · close · volume | yahoo: `change` · `change_percent` |
  | `equity_historical` (yahoo · kis) | date · open · high · low · close · volume | kis: `trade_value` |
  | `stock_risk` (kis) | symbol · name · benchmark · start_date · end_date · observations · last_close · period_return · annual_return · annual_volatility · sharpe · beta · correlation · alpha · max_drawdown · benchmark_return | 계산은 `core/common/risk.py` |
  | `account_balance` (kis, local) | symbol · name · quantity · avg_price · last_price · market_value · profit_loss · profit_loss_rate · weight (+ metadata 계좌 요약) | kis: `orderable_quantity` · `change_percent` · `purchase_amount` |
  | `order_preview` (kis, local) | symbol · side · quantity · order_type · price · estimated_amount · status · message — 보내지 않는다 | kis: `account`(가림) · `env` · `tr_id` · `request_body` |
  | `theme_series` (sec · fred · altdata, `ThemeSeries`) | date · period · symbol · name · value · unit · estimate (+ metadata headline · subline · note · as_of · refs) | `theme` 선택지가 다르다 — 회사 묶음은 sec `utils/themes.THEMES`, 통계 묶음은 fred `utils/themes.THEMES`. `theme=custom` 이면 직접 고른다: sec `symbols · item · measure · base_symbols · base_item · period · projection`, fred `symbols · measure · period` — 설정 › 위젯의 '테마 만들기' 가 내 위젯의 고정 파라미터로 저장한다. altdata 는 모아 둔 로컬 SQLite 를 읽는다 (`utils/themes.THEMES`) |
  | `futures_positioning` (altdata) | symbol · name · date · net · change | altdata: `group` · `net_pct_oi` · `percentile`(최근 3년) |
  | `treasury_auctions` (treasury · altdata) | date · term · offering · high_yield · bid_to_cover | `cusip` · `reopening` · `dealer_pct` · `direct_pct` · `indirect_pct`, altdata 는 `cover_vs_avg` 도 |
  | `fed_odds` (kalshi) | meeting · outcome · probability | kalshi: `volume` |
  | `ai_datacenters` (epoch) | date · name · owner · power_mw | epoch: `country` |
  | `dataset_catalog` (altdata) | dataset · title · source · source_url · rows · data_as_of · fetched_at · status | altdata: `frequency` · `topic` · `topic_url` · `terms` · `message` |
  | 산업 지표 (`industry_indicator` 상속, kosis) | date · category · value · unit · yoy · mom | kosis: `item_id` · `item_name` · `category_id` · `category_name` · `measure` · `flow` |
- provider 를 전제한 기본값을 두지 않는다 (`curr="USD"`, `country="KR"` ✗) — 값은 provider 의 extract 가 채운다.
- 파라미터도 같다 — 공통 파라미터만 표준에. 소스 고유 파라미터(KOSIS `prd_se` …)는 provider QueryParams 에.

### QueryParams — 요청 파라미터

| 클래스 속성 | 뜻 | 쓰는 곳 |
|---|---|---|
| 필드 | 표준 이름의 파라미터. 타입 · 기본값 · 범위(`ge`/`le`) · `Literal` 선택지를 pydantic 으로 | ① 에서 검증 |
| `__alias_dict__` | `{표준 이름: 소스 파라미터 이름}` | ② 에서 `query.to_source_params()` 가 소스 이름으로 바꿔 내보낸다 |
| `__json_schema_extra__` | `{필드: {"choices": [...], "multiple_items_allowed": True}}` | `/api/data/{p}/{m}/schema` · `/docs` — 화면 폼 (드롭다운 · 여러 개 입력) |

- 모르는 파라미터는 막는다 (`extra="forbid"`) → 422.
- `multiple_items_allowed` 인 필드는 **쉼표로 이은 문자열**로 받는다 (`symbol="DGS10,DGS2"`). 나누는 것은 ② 의 일이다.
- `to_source_params()` → `None` 을 뺀 값을 **JSON 꼴**(날짜 → `"YYYY-MM-DD"`)로, 소스 이름으로.

### Data — 결과 행

| 클래스 속성 | 뜻 | 쓰는 곳 |
|---|---|---|
| 필드 | 표준 이름의 칸 · 타입 | ③ 에서 검증 |
| `__alias_dict__` | `{표준 이름: 소스 키}` | ③ 의 `model_validate` 가 소스 키를 표준 이름으로 받아들인다 (표준 이름으로 와도 된다) |
| `@field_validator(…, mode="before")` | 소스 값 정규화 (`"1,234.5"` → `1234.5`, `"202401"` → `date(2024,1,1)`, `"."` → `None`) | ③ |
| `__json_schema_extra__` | 칸의 화면 힌트 | `/schema` |

- 선언하지 않은 칸도 버리지 않는다 (`extra="allow"`) — 소스가 더 준 칸이 그대로 나간다.

### MetaResult — 행 + 표 전체 정보

```python
MetaResult(result=list[<P><Model>Data], metadata={…})
```
행마다 같은 정보(통계표 이름 · 단위 · 계열 제목 · 적재 여부)는 행에 반복하지 않고 `metadata` 로. 실행기가 풀어서 `results` ← `result`, `extra.metadata` ← `metadata`. (OpenBB 의 `AnnotatedResult` 자리)

---

## 3. ① transform_query — 파라미터를 모델로

```python
@staticmethod
def transform_query(params: dict[str, Any]) -> FredSeriesQueryParams:
    return FredSeriesQueryParams(**params)
```

**받는 것** — `params: dict[str, Any]`
- 경로의 쿼리스트링 그대로 (`provider` 는 빠져 있다). 값은 대개 **문자열**이다 (`"2026-11-01"`, `"false"`).
- command 안의 `ctx.query(...)` 로 오면 파이썬 값일 수도 있다.

**하는 일** — 소스를 부르기 전에 끝낼 수 있는 것 전부
1. 기본값 채우기 — 소스 규칙상 필요한 것 (ECOS · KOSIS: 기간이 비면 최근 10년)
2. 형 변환 · 검증 — 모델이 한다 (`"2026-11-01"` → `date`, `"false"` → `False`, `Literal` 밖이면 오류)
3. 정규화 — `field_validator` 로 (대문자로, `"all"` → 전체 키 목록, 선택지 검사)

**하지 않는 것** — 네트워크 · DB · 키 읽기. 여기서는 아무것도 부르지 않는다.

**내보내는 것** — `<P><Model>QueryParams` 객체 하나. 이후 단계는 dict 가 아니라 이 객체만 본다.

```python
# 입력
{"symbol": "DGS10,DGS2", "start_date": "2026-11-01"}
# 출력
FredSeriesQueryParams(symbol='DGS10,DGS2', start_date=date(2026, 11, 1), end_date=None,
                      frequency=None, aggregation_method='eop', transform=None, limit=100000)
# 소스 이름으로 (② 에서 씀)
query.to_source_params() == {'series_id': 'DGS10,DGS2', 'observation_start': '2026-11-01',
                             'aggregation_method': 'eop', 'limit': 100000}
```

**실패** — `ValueError`(pydantic `ValidationError` 포함)를 던지면 실행기(`Fetcher.make_query`)가 **422 `invalid_params`** 로 바꾼다.
local target 이면 exe 에서 같은 `transform_query` 로 한 번 더 검증한다 (서버가 보낸 JSON 을 다시 모델로 — exe 는 MarketPulsePlatform/worker).

---

## 4. ② extract_data · aextract_data — 소스에서 받아 행까지

```python
@staticmethod
def extract_data(query: FredSeriesQueryParams, credentials: dict[str, str] | None, **kwargs: Any) -> list[dict]:
    ...                                    # 동기 — http.make_json_request · requests · pykrx · DB 세션

@staticmethod
async def aextract_data(query: FredSeriesQueryParams, credentials: dict[str, str] | None, **kwargs: Any) -> list[dict]:
    ...                                    # 비동기 — http.amake_json_request
```

**받는 것**
| 인자 | 꼴 |
|---|---|
| `query` | ① 의 QueryParams 객체 |
| `credentials` | `{"<provider>_<이름>": 값}` — **이 provider 가 선언한 키만** 들어 있다 (실행기가 거른다). 사용자 키가 있으면 사용자 키, 없으면 운영자 환경 변수. 꺼낼 때는 `require_key(credentials, "fred")` → 없으면 424 |
| `**kwargs` | 실행 쪽이 넣어 주는 것. db target: `db=` SQLAlchemy 세션 |

**하는 일** — 소스 하나와의 대화
1. 요청 만들기 — `query.to_source_params()` + 키 + 소스 고정 파라미터. 여러 값(`"A,B"`)을 나눠 여러 번 부르는 것도 여기서
2. 부르기 — HTTP 는 `core.common.http` 로만, 라이브러리는 함수 안에서 import
3. 소스 오류 해석 — 소스가 200 에 오류 코드를 실어 보내면(ECOS `RESULT.CODE`, KOSIS `err`) 알맞은 오류로 (`UnauthorizedError` 401 · `RateLimitError` 429 · `UpstreamError` 502). '데이터 없음' 코드는 오류가 아니라 **빈 목록**
4. **행으로 만들기 — 가공은 모두 여기서 끝낸다**
   - 응답에서 필요한 부분 꺼내기, 요청 여러 번의 결과 묶기 · 날짜로 합치기 (FRED: 계열별 값 → 날짜 하나에 계열 칸들)
   - 정렬 · `limit` 자르기 · 조건 거르기 (`query` 를 본다 — db 순위 · 스크리너)
   - 여러 행을 보는 계산 (KOSIS yoy · mom, Yahoo 전 봉 대비 change)
   - 고정값 · 기본값 채우기 (KRX: `country="KR"`, `curr="KRW"`)
   - 값이 비었으면 `add_warning("…")`

**하지 않는 것** — Data 모델 검증. 그건 ③ 의 일이다. 소스 키를 표준 이름으로 바꾸는 것도 직접 하지 않아도 된다 — Data `__alias_dict__` 가 ③ 에서 바꾼다.

**내보내는 것** — **`model_validate` 에 바로 넣을 행**
- `list[dict]` — 보통. 한 줄짜리 결과도 `[{…}]` 로 (QuantLib)
- `{"rows": list[dict], "metadata": dict}` — 표 전체 정보가 있을 때 (FRED 계열 정보 · KOSIS 통계표 · db 퀀트 적재 여부)
- 키는 표준 이름이어도, Data `__alias_dict__` 에 적은 소스 키여도 된다
- 받아 올 것이 없으면 빈 목록 (오류 아님 — 실행기가 404 `empty_data` 로)
- local target(사용자 PC exe 에서 돈다)이면 **JSON 으로 보낼 수 있는 값만** (`dict` · `list` · `str` · 숫자 · `bool` · `None` — 날짜는 문자열로)

```python
# FRED 출력 — 날짜로 합친 행 + 계열 정보
{"rows": [{"date": "2026-11-02", "symbol": "DGS10", "value": 4.1, "name": "10-Year", "unit": "Percent"},
          {"date": "2026-11-02", "symbol": "DGS2", "value": 3.6, "name": "2-Year", "unit": "Percent"},
          {"date": "2026-11-03", "symbol": "DGS2", "value": 3.55, "name": "2-Year", "unit": "Percent"}],   # 세로형 · 요청 순서
 "metadata": {"DGS10": {"title": "10-Year", "units": "Percent", "frequency": "Daily", …}, "DGS2": {…}}}
# + 경고 "DGS10: 값이 없는 날짜 1개"
```

**동기 · 비동기 둘 다 쓸 때** — 같은 행을 내야 한다. 요청 만들기 · 행 만들기는 모듈 함수로 빼서 둘이 같이 쓴다 (FRED: `_observation_params` · `_series_block` · `_to_rows`).

| 부르는 쪽 | 먼저 쓰는 것 | 없으면 |
|---|---|---|
| `await executor.execute(...)` · `await Fetcher.fetch_data(...)` | `aextract_data` | `extract_data` 를 워커 스레드에서 |
| `executor.execute_sync(...)` · `Fetcher.fetch_data_sync(...)` | `extract_data` | `aextract_data` 를 이벤트 루프 하나 띄워서 |

**어디서 도는가** — fetcher 의 베이스가 정한다 (`target`)
| 베이스 | target | ② 가 도는 곳 |
|---|---|---|
| `ApiFetcher` · `LibraryFetcher` · `ComputeFetcher` | server | 이 서버 |
| `LocalFetcher` | local | 사용자 PC 의 exe — 키는 보내지 않는다 |
| `DbFetcher` | db | 이 서버, 실행기가 연 DB 세션으로 (동기 `extract_data(…, db=세션)` 만) |

**실패** — `MpError` 는 그대로 올라간다. 그 밖의 예외는 실행기가 **502 `upstream_error`** 로 감싼다.

---

## 5. ③ transform_data — 행을 Data 모델로 (검증만)

```python
@staticmethod
def transform_data(query: EcosSeriesQueryParams, data: list[dict], **kwargs: Any) -> list[EcosSeriesData]:
    return [EcosSeriesData.model_validate(d) for d in data]
```

**꼴은 이 두 가지뿐이다** (`tests/test_conventions.py` 가 지킨다):
```python
return [<P><Model>Data.model_validate(d) for d in data]                                                   # 보통
return MetaResult(result=[<P><Model>Data.model_validate(d) for d in data["rows"]], metadata=data["metadata"])   # 표 전체 정보가 있을 때
```

**받는 것** — `query` (① 의 객체) · `data` (② 의 출력 그대로)

**하는 일** — 행마다 `<P><Model>Data.model_validate(d)` 하나
- `__alias_dict__` 로 소스 키 → 표준 이름
- `field_validator` 로 값 정규화 (`"1,234"` → `1234.0`, `"202401"` → `date(2024, 1, 1)`, `"."` → `None`)
- 타입 검사 (`"2026-11-02"` → `date`)

**하지 않는 것** — 나누기 · 합치기 · 정렬 · 거르기 · 계산 · 경고. 모두 ② 에서 끝났다.

**내보내는 것** — 반환 타입은 fetcher 선언 `Fetcher[Q, R]` 의 `R` (`list[<P><Model>Data]`).
```python
# FRED 출력
MetaResult(
  result=[FredSeriesData(date=date(2026, 11, 2), symbol='DGS10', value=4.1, name='10-Year', unit='Percent'),
          FredSeriesData(date=date(2026, 11, 2), symbol='DGS2', value=3.6, name='2-Year', unit='Percent'),
          FredSeriesData(date=date(2026, 11, 3), symbol='DGS2', value=3.55, name='2-Year', unit='Percent')],
  metadata={'DGS10': {'title': '10-Year', 'units': 'Percent', 'frequency': 'Daily', …}, 'DGS2': {…}})
```

**실패** — 행이 모델과 맞지 않으면(`ValidationError`) 실행기가 **500 `processing_error`** 로 — ② 가 낸 행을 고친다.
빈 목록을 내면 실행기가 **404 `empty_data`** 로 응답한다 (metadata 는 오류 본문에 실린다).

---

## 6. 가공용 Data (ProcessData) — 로직을 태우는 가공

provider(fetcher)는 받아 오기와 **간단한 가공**까지만 한다. 로직을 태우는 가공은 fetcher 밖에서, **원본 표준 모델의 행을 받아 칸마다 함수로** 값을 만든다.

```python
# providers/process_models/stock/price_performance.py   →  GET /api/data/yahoo/PricePerformance?symbol=AAPL

def cumulative_return(row, rows):                     # 가공 함수 — 순수 함수, 인자 이름으로 받는다
    base = next((r.close for r in rows if r.close), None)
    return round((row.close / base - 1) * 100, 4) if base and row.close is not None else None

def intraday_range(row):
    return round((row.high - row.low) / row.low * 100, 4) if row.high is not None and row.low else None


class PricePerformanceData(ProcessData):
    """종목 성과 — 누적 수익률 · 일중 변동폭"""

    __source__ = PriceHistoryData                     # 무엇을 가공하나 — 표준 모델의 Data
    __calc_dict__ = {                                 # 칸 = 함수
        "cumulative_return": cumulative_return,
        "intraday_range": intraday_range,
    }

    date: date                                        # __calc_dict__ 에 없으면 원본의 같은 이름 칸 그대로 (select)
    close: Optional[float] = None
    cumulative_return: Optional[float] = None
    intraday_range: Optional[float] = None
```

| 선언 | 뜻 |
|---|---|
| `__source__` | 가공할 표준 모델의 `Data`. 이것을 주는 provider 들이 경로의 provider 선택지가 되고, 파라미터는 원본 표준 모델의 것을 그대로 받는다 |
| `__calc_dict__` | `{칸 이름: 함수}`. 함수가 그 칸 값을 만든다 |
| 그 밖의 칸 | 원본 행의 같은 이름 칸을 그대로 (원본에 없는 이름이면 클래스 정의 때 오류) |

**가공 함수가 받을 수 있는 인자** — 이름으로 골라 받는다 (모르는 이름은 클래스 정의 때 오류)
| 인자 | 값 |
|---|---|
| `row` | 지금 행 (원본 Data) |
| `prev` | 직전 행 (첫 행이면 `None`) |
| `first` | 첫 행 |
| `rows` | 원본 행 전부 |
| `i` | 지금 행 번호 (0부터) |
| `query` | 조회 파라미터 (원본 provider 의 QueryParams) |

**흐름**
```
GET /api/data/yahoo/PricePerformance?symbol=AAPL
  → 원본 조회 — executor.execute("yahoo", "PriceHistory", …)   ① → ② → ③ 그대로 (target · 캐시 · 경고)
                 yahoo 는 local 이라 ② 는 사용자 PC 에서
  → [서버] PricePerformanceData.apply(행)                       행 하나 → 행 하나, 칸마다 함수
  → MpResponse (extra.process = "PricePerformanceData", warnings · metadata 는 원본 것)
```
- 행 하나 → 행 하나 (1:1). 순서는 원본 그대로.
- 함수에서 예외가 나면 500 `processing_error`.
- 원본을 주는 provider 가 없으면 경로가 생기지 않는다.

---

## 7. 실행기가 하는 일 — fetcher 밖

fetcher 는 세 단계만 쓴다. 나머지는 `QueryExecutor` 한 곳이 한다 (`core/query/executor.py`).

```
1  provider · model 로 fetcher 찾기                          없으면 404 not_found
2  credentials 를 이 provider 가 선언한 키만 남기기
3  make_query            → ① transform_query                 422
4  캐시 조회 (허용 provider · server target 만)               hit 이면 끝
5  Extractor(target)     → ② extract · aextract              502 · 503
6  ③ transform_data                                          500
7  MetaResult 풀기 · 빈 결과 404 · 경고 모으기 · 캐시 저장
8  MpResponse 로 감싸기
```

**최종 응답** (`GET /api/fred/series?symbol=DGS10,DGS2&start_date=2026-11-01`)
```json
{
  "id": "…",
  "results": [
    {"date": "2026-11-02", "symbol": "DGS10", "value": 4.1, "name": "10-Year", "unit": "Percent"},
    {"date": "2026-11-02", "symbol": "DGS2", "value": 3.6, "name": "2-Year", "unit": "Percent"},
    {"date": "2026-11-03", "symbol": "DGS2", "value": 3.55, "name": "2-Year", "unit": "Percent"}
  ],
  "provider": "fred",
  "warnings": [{"category": "MpWarning", "message": "DGS10: 값이 없는 날짜 1개"}],
  "chart": null,
  "extra": {
    "model": "Series",
    "params": {"symbol": "DGS10,DGS2", "start_date": "2026-11-01"},
    "metadata": {"DGS10": {"title": "10-Year", "units": "Percent", …}, "DGS2": {…}},
    "cache": "miss"
  }
}
```
`extra.cache` 는 캐시를 거친 조회에만 붙는다 (`CACHE_PROVIDERS` 에 그 provider 가 있을 때 — `"hit"` · `"miss"`). `extra.metadata` 는 ③ 이 `MetaResult` 를 냈을 때만.
오류는 `{"detail": {"code": …, "message": …, …}}` — 화면은 `code` 로 분기한다.

---

## 8. 단계별 책임 — 헷갈릴 때

| 이건 어디에? | 단계 |
|---|---|
| 기간 기본값 (비면 최근 10년) | ① |
| `"all"` → 전체 분류 키, 선택지 검사 | ① (`field_validator`) |
| 표준 이름 → 소스 파라미터 이름 | QueryParams `__alias_dict__` (② 에서 `to_source_params()`) |
| `"A,B"` 를 나눠 여러 번 요청 | ② |
| 소스의 '데이터 없음' 코드 → 빈 목록, 키 오류 → 401 | ② |
| 소스 키 → 표준 이름 | Data `__alias_dict__` (③ 의 `model_validate`) |
| `"1,234"` → `1234.0`, `"."` → `None` | Data `field_validator` (③) |
| 정렬 · limit · 조건 거르기 · 날짜로 합치기 | ② |
| 증감률 · 전 봉 대비처럼 그 소스만의 간단한 계산 | ② |
| 고정값 · 기본값 칸 채우기 (`country="KR"`) | ② |
| 값이 빈 날 경고 | ② (`add_warning`) |
| 여러 provider 에 같이 쓰는 파생 값 · 업무 규칙 · 서버에만 둘 계산 (원본 행 1:1) | 가공용 Data (`providers/process_models`) |
| 여러 provider · 여러 모델을 합치는 계산 (금리차 · 국가별 개념) | fetcher 에 두지 않는다 — fetcher 는 다른 fetcher 를 부르지 않는다. 지금은 자리가 없다 (필요해지면 정한다) |
| 캐시 · 키 거르기 · 오류 코드 · 봉투 | 실행기 |
