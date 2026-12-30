# MarketPulse Platform — 개발 문서

TET 파이프라인 · `QueryParams`/`Data` 추상화 · provider 레지스트리 위에 선 Mp 데이터 플랫폼이다.
provider: fred · yahoo · ecos · kosis · krx · kis · quantlib · db · marketpulse · altdata(로컬 SQLite `ALTDATA_DB`, 기본 `var/altdata.db`) 외 (`GET /api/providers`). 계획: `.claude/plans/tet-platform.plan.md`

## 층 — import 방향 (거꾸로는 안 된다, `tests/test_architecture.py` 가 지킨다)

```
core.common  ←  core.abstract  ←  core.query  ←  app
                      ↑                          │
                  providers  ←───────────────────┘
                      ↑
                   worker (사용자 PC 의 fetcher.exe — FastAPI 를 모른다)
```

## 구조

```
MarketPulsePlatform/
  core/                      플랫폼 공통 기반 — 특정 소스 · 화면을 모른다. `from MarketPulsePlatform.core import X` (지연 로딩)
    common/                  errors(code 포함) · warning_ctx · http(json · text) · credentials(require_key) · cache · mp_response
    abstract/                models(QueryParams · Data) · fetcher(Fetcher · Target) · base_fetchers · result(MetaResult) · provider
    standard_models/<모델>.py   표준 모델 — 공통 파라미터 · 칸의 약속 (경로를 만들지 않는다, 도메인 폴더 없음)
    query/                   registry · extract(Server · Local · Db) · caching(CachePolicy) · executor · context(CommandContext) · router(include_routers — 라우터 파일 자동 등록)
  providers/
    models/<provider>/                    provider 하나 = 폴더 하나 (__init__.py 에 <p>_provider = Provider(...))
    process_models/<도메인>/<가공>.py     가공용 Data — 원본 표준 Data 행 + 칸마다 함수
  app/
    settings.py              환경 변수는 여기서만 읽는다
    deps.py                  조립 — 레지스트리 · 캐시 · Extractor · 키 저장소 · 요청 컨텍스트
    main.py                  오류 응답 하나의 꼴 · 라우터 자동 등록 · 모델 경로 자동 생성
    api/data.py              게이트웨이 /api/providers · /api/data/{p}/{m}(/schema)
    auth.py                  비밀번호 해시(scrypt) · 로그인 토큰(JWT HS256)
    api/auth.py              /api/auth/register · login · me
    api/widgets.py           /api/widgets/* — 카탈로그 · 유형 · 내 위젯 · 기본 위젯 · 설정
    db/session.py            DATABASE_URL(데이터 DB, 조회 전용) · APP_DATABASE_URL(사용자 · 위젯) → 세션 공장
    db/models.py             앱 DB 테이블 — users · widget_types · widgets · widget_prefs
    widgets/                 위젯 규칙 — 코드값 · 매핑 완성 검사 · 기본 위젯(builtin/*.json) · 호출 게이트
    realtime/                로컬 Fetcher 워커 풀 (/ws/fetcher → LocalExtractor)
  worker/                    사용자 PC 의 로컬 Fetcher (MarketPulseFetcher.exe) — 아래 '로컬 Fetcher'
tests/                       네트워크 · 실제 Redis 없이 돈다
web/                         화면 (React + Vite) — 이 API 에 맞춘 MarketPulse 프론트. 따로 빌드 · 배포 (web/README.md)
```

## 조회 파이프라인 — `core/query/executor.py` 한 곳

각 단계(transform_query · extract_data · transform_data)가 무엇을 받고 · 하고 · 내보내는지는 **[docs/TET.md](TET.md)**.

```
GET /api/<도메인>/<command>?provider=…&…     (app/api 에 선언한 command. 또는 게이트웨이 /api/data/<provider>/<모델>)
  1 [서버]   make_query       파라미터 검증 · 별칭 정규화                         422 invalid_params
  2 [서버]   캐시 조회         허용 provider(CACHE_PROVIDERS) · target=server 만   hit 이면 끝 (extra.cache="hit")
  3 [target] extract          server: 이 서버 · local: 사용자 PC exe · db: 중앙 DB   502 · 503 fetcher_offline · db_unavailable
  4 [서버]   transform_data   Data 모델로 검증만 (MetaResult 면 extra.metadata 로)       500 processing_error
  5 [서버]   빈 결과 404 empty_data → 캐시 저장 → MpResponse {id, results, provider, warnings, chart, extra}
```
오류 응답은 하나의 꼴: `{"detail": {"code": ..., "message": ..., ...}}` — 화면은 status 가 아니라 `code` 로 분기한다.

## 시작

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"     # 의존성 설치. 필요하면 ".[dev,krx,quant,backtest]" (provider 는 폴더로 자동 인식)
copy .env.example .env                              # 키 채우기
.venv\Scripts\python -m uvicorn MarketPulsePlatform.app.main:app --reload
# http://127.0.0.1:8000/docs   — 등록된 모델마다 경로와 파라미터 · 선택지가 보인다
# http://127.0.0.1:8000/api/data/fred/FredSeries?symbol=DGS10
# http://127.0.0.1:8000/api/data/krx/StockList?asset_class=etf
.venv\Scripts\python -m pytest
cd web && npm test                                   # 화면 테스트 (vitest — src/__tests__, 순수 계산 · 위젯 등록표). CI 는 lint → test → build
```

| 환경 변수 | 쓰임 |
|---|---|
| `FRED_API_KEY` · `ECOS_API_KEY` · `KOSIS_API_KEY` · `KIS_APPKEY` · `KIS_APPSECRET` · `KIS_ENV` | 운영자 키 (사용자 키가 없을 때) |
| `REDIS_URL` | 캐시 Redis. 없으면 캐시하지 않는다 |
| `CACHE_PROVIDERS` | 캐시를 허용할 provider (예: `fred,ecos,kosis`) — 약관상 결과를 사용자끼리 나눠도 되는 것만 |
| `DATABASE_URL` | db · marketpulse provider 가 읽는 데이터 DB (배치 적재 표). 없으면 그 모델은 503 |
| `APP_DATABASE_URL` | 앱 DB (users · user_widgets … · user_quant_* · user_backtest_* · 기준 데이터 표). 운영은 `DATABASE_URL` 과 같은 SQLite 파일. 빈 DB 일 때만 테이블을 만든다 (행은 넣지 않는다) |
| `SECRET_KEY` | 로그인 토큰(HS256) 서명 키. **운영에서는 반드시** |
| `AUTH_COOKIE_NAME` | 새로 고침 쿠키 이름 (기본 `refresh_token`, 경로 `/api/auth`) |
| `WIDGET_GATE` · `WIDGET_GATE_LOCAL` | 위젯에 없는 데이터 호출 — `off` · `log`(서버 기본) · `enforce`(local 기본, 404 `api_not_registered`) |
| `ANTHROPIC_BASE_URL` · `ANTHROPIC_AUTH_TOKEN` | 화면 Copilot 패널이 부를 Claude 게이트웨이(프록시)와 그 토큰. 없으면(`ANTHROPIC_API_KEY` 도 없으면) 패널은 MCP 연결 안내만 보인다 |
| `COPILOT_MODEL` · `COPILOT_HOURLY_LIMIT` | 패널 모델(기본 `claude-opus-5-5`) · 사용자당 시간당 질문 수(기본 30) |
| `MCP_TOKEN_EXPIRE_DAYS` · `MCP_HOURLY_LIMIT` | MCP 연결 토큰 수명(기본 30일) · 사용자당 시간당 도구 호출 수(기본 300) |
| `ALERT_CHECK_MINUTES` | 가격 알림 전체 검사 주기(기본 15분, 0 = 끔) |

로그인: `POST /api/auth/login` 이 준 `access_token` 을 `Authorization: Bearer <토큰>` 으로 붙인다. 없으면 익명이다. 관리자는 `users.role = 'admin'`.

## 위젯

위젯 정의는 **운영 DB 행**이다 (`user_widgets` + 자식 표, `user_id` NULL = 기본 제공). 코드에 위젯 정의를 두지 않는다.

- `/api/user-widgets` — 코드표 · 데이터 카탈로그(`data_model_*`, 기동할 때 Fetcher 등록 정보로 동기화) · 기본 위젯 · 내 위젯 CRUD · 내 설정
- `/api/admin/*` — 위젯 유형 · 카탈로그 동기화 · 깨진 위젯 점검 · 캐시 비우기 (관리자)
- **게이트** — 기본 위젯 + 내 위젯 행의 endpoint 가 가리키는 (provider, model) 만 부를 수 있다 (`{provider}` 자리는 그 모델을 등록한 모든 provider)
- 게이트웨이 `/api/data/{p}/{m}` 는 위젯이 늘 붙이는 파라미터를 너그럽게 받는다 — `period=1y` → 날짜, 모르는 파라미터는 빼서 `extra.ignored_params`, 날짜 행은 최신이 위로 (`app/services/gateway.py`)

## marketpulse provider — 이 서버가 계산하는 값

읽기는 provider 모델, 쓰기는 일반 경로다.

| 모델 (`/api/data/marketpulse/<모델>`) | 쓰임 |
|---|---|
| `BacktestResult` · `BacktestCompare` | 적재된 월별 패널로 전략 · 포트폴리오 백테스트 (로그인) |
| `QuantDataset` · `QuantRanking` | 퀀트 대시보드 — 적재된 산출물 · 전략 기준 합성 · 기준월 순위 (로그인) |
| `PortfolioSummary` · `PortfolioHoldings` · `PortfolioAllocation` · `PortfolioPerformance` · `PortfolioTransactions` | 내 포트폴리오 — 거래 기록으로 계산한 요약 · 보유(평균 단가법) · 비중 · 성과 · 거래 목록 (로그인). `portfolio` 를 비우면 기본 포트폴리오 |
| `ServerSummary` · `ServerSystem` · `ServerTraffic` · `ServerEndpoints` · `ServerRequests` | 운영 모니터링 (관리자 전용 — `Fetcher.admin_only`) |

쓰기: `/api/user-portfolio` (포트폴리오 · 거래), `/api/strategies` · `/api/quant-portfolios` (전략 · 종목 묶음), `/api/backtest/items` · `/runs` (백테스트 랩 저장소).
백테스트 엔진은 numpy · pandas 를 계산할 때 import 한다 (`pip install .[backtest]`).

## 내 데이터 — 관심종목 · 포트폴리오 · 알림 · 스크리너 · Copilot

모두 로그인한 사용자 것이다. 시세는 데이터 DB 의 마지막 일별 종가(`marketpulse/utils/quotes.py`), 원화 환산은 `USDKRW` 일별 환율.

| 경로 | 쓰임 | 화면 |
|---|---|---|
| `/api/watchlist` | 묶음 CRUD · 종목 넣고 빼기 · `my-tickers` · `quick-add` · `quick-remove` (머리줄 ☆) | Portfolio › Watchlist |
| `/api/user-portfolio` | 포트폴리오 · 거래(BUY · SELL · DIVIDEND) 넣기 · 고치기 · 지우기 — 읽기는 `marketpulse/Portfolio*` 모델 (`marketpulse/utils/portfolio.py`). 위젯은 DB 행(`portfolio-*`), 머리줄 `PortfolioBar` 가 화면 변수 `portfolio` · `pf_rev` · `portfolio_tx` 로 잇는다 | Portfolio › Holdings |
| `/api/alerts` | 가격 · 등락률 알림 — 한 번 울리면 꺼진다. 앱이 `ALERT_CHECK_MINUTES` 마다, 사용자가 목록을 열 때 검사 (`app/services/alerts.py`) · `unread` = 머리줄 종 배지 | Portfolio › Alerts |
| `/api/screener` | 조건 검색(`/fields` 의 범위 칸 · 시장 · 섹터 · 정렬) · 프리셋 · 저장한 조건 | Screener |
| `/api/mcp` | MCP 서버(Streamable HTTP · 상태 없음) — 사용자 자신의 Claude 가 읽기 도구(`list_models` · `describe_model` · `get_data` · `my_watchlists` · `my_portfolios`)를 부른다 (`app/api/mcp.py`) | 머리줄 ✦ › 내 Claude 로 쓰기 |
| `/api/copilot` | `status` · `mcp-token`(MCP 연결 토큰) · `chat`(SSE, 게이트웨이가 있을 때) — 패널은 위젯도 만든다 (`app/services/copilot.py`) | 머리줄 ✦ |

- 스크리너 프리셋은 `quant_factor_catalog` 의 `category='screen'` 행이다 (`params` = 조건 JSON).
- 서버에는 Anthropic 키를 두지 않는다. 기본은 MCP — Copilot 패널의 "연결 토큰 만들기"가 아래 명령을 보여 준다.

  ```bash
  claude mcp add --transport http marketpulse https://<API 주소>/api/mcp --header "Authorization: Bearer <MCP 토큰>"
  ```
  Claude Desktop 은 `npx mcp-remote <주소> --header Authorization:${MP_AUTH}` 로 붙인다 (패널이 설정 JSON 을 준다).
- 화면 패널은 `ANTHROPIC_BASE_URL` 게이트웨이(사내 LLM 게이트웨이 · Bedrock/Vertex 프록시 등)가 있을 때 켠다.
  개인 Claude 구독(Pro · Max) 로그인을 프록시로 돌려 여러 사용자에게 쓰게 하지 않는다 — 구독은 본인 사용용이다.
- 두 길 모두 도구가 부르는 데이터는 `/api/data/{p}/{m}` 과 같은 길(`run_query`)을 지난다 — 게이트 · 캐시 · 오류가 같다.
  운영자 키가 갖춰진 provider 의 모델만 카탈로그에 싣는다.

## 기준 데이터 — 코드가 아니라 DB 행

선택지 · 표시 이름 · 목록은 코드에 두지 않는다. 운영 서버 DB 에 **직접 적재**하고(SQL · 관리 화면), 고치거나 끌 때도 행을 고친다.
마이그레이션 · 시드 코드는 두지 않는다 — 빈 DB 에는 표만 생긴다.

| 표 | 내용 | 쓰는 곳 |
|---|---|---|
| `common_codes` | 위젯 코드표(`RENDERER` · `BIND_TYPE` · `FIELD_ROLE` · `FIELD_FORMAT` · `SPEC_*` · `CELL_TYPE` · `TRANSFORM` · `TAB_FILTER`) · 화면 변수(`SCREEN_VAR`) · 키 칸 이름(`CREDENTIAL_FIELD`) | `/api/user-widgets/codes` · 위젯 검증 · `/api/providers` |
| `data_sources` | provider 표시 이름 · 설명 · 묶음(`grp`) · 키 안내 · 호출 한도 · 데이터 범위. 동기화는 새 provider 행만 만들고 표시 정보는 덮지 않는다 | `/api/providers` · 위젯 출처 표기 |
| `menu_management` | 화면(1단계, `menu_path` = 주소) · 탭(2단계, `?tab=`) · 관리자 화면(`user_type_cd='admin'`) | 헤더 메뉴 · 라우팅 · 화면 이름 · 탭 목록 |
| `quant_factor_catalog` | 팩터 · 모델 · 매크로 지표 · 벤치마크 · 유니버스 (첫 행이 기본값) | 전략 · 포트폴리오 · 백테스트 선택지와 검증 |
| `user_quant_strategies` (`builtin='Y'`) | 기본 제공 전략 (첫 행이 기본 전략) | 퀀트 · 백테스트 |
| `user_widgets` 계열 (`user_id` NULL) | 기본 제공 위젯 | 위젯 메뉴 · 게이트 |

테스트는 같은 행을 `tests/fixtures/reference/*.json` 에서 넣는다 (`reference` 픽스처).

## provider 추가

구조 기준은 ECOS (`providers/models/ecos/`) — 자세한 규칙 · 템플릿은 `.claude/skills/mp-provider/SKILL.md`. 폴더 바로 아래는 `__init__.py`(등록) + 모델 파일(클래스만), 함수는 전부 `utils/helpers.py`.

1. **표준 모델** — `core/standard_models/<모델>.py` 에 `<모델>QueryParams` · `<모델>Data` (어느 provider 든 공통으로 주는 칸만). 경로는 만들지 않는다. 이미 있으면 재사용 — 같은 표준을 상속한 provider 경로들은 표준 칸을 똑같이 준다.
2. **fetcher** — `providers/models/<p>/<모델>.py` 에 `<P><모델>QueryParams` · `<P><모델>Data` · `<P><모델>Fetcher`. TET 세 단계를 fetcher 마다 직접 `@staticmethod` 로 쓴다 (`tests/test_conventions.py` 가 지킨다):

   ```python
   class FredSeriesQueryParams(SeriesQueryParams):
       __alias_dict__ = {"symbol": "series_id"}                         # 표준 이름 → 소스 파라미터 이름
       __json_schema_extra__ = {"frequency": {"choices": ["d", "m"]}}   # 화면 힌트 (/schema · /docs)

   class FredSeriesData(SeriesData):
       __alias_dict__ = {"date": "obs_date"}                            # 표준 이름 → 소스 키

   class FredSeriesFetcher(ApiFetcher[FredSeriesQueryParams, list[FredSeriesData]]):
       @staticmethod
       def transform_query(params: dict[str, Any]) -> FredSeriesQueryParams: ...
       @staticmethod
       async def aextract_data(query, credentials, **kwargs) -> list[dict]: ...   # 또는 동기 extract_data — 가공은 여기서 끝낸다
       @staticmethod
       def transform_data(query, data, **kwargs) -> list[FredSeriesData]:
           return [FredSeriesData.model_validate(d) for d in data]           # 검증만 — 꼴은 이것 하나
   ```

   받아 오기는 `extract_data`(동기 — `http.make_json_request` · requests · pykrx · DB)와 `aextract_data`(비동기 — `http.amake_json_request`) 중 하나 또는 둘 다 쓴다. 부르는 쪽이 방식을 고르고, 그 방식이 없으면 다른 쪽을 감싸 돌린다:

   | 부르는 곳 | API | 먼저 쓰는 것 |
   |---|---|---|
   | 웹 요청 | `await executor.execute(...)` · `await Fetcher.fetch_data(...)` | `aextract_data` (없으면 `extract_data` 를 워커 스레드에서) |
   | 배치 · 스크립트 · 노트북 · exe | `executor.execute_sync(...)` · `Fetcher.fetch_data_sync(...)` | `extract_data` (없으면 `aextract_data` 를 이벤트 루프 하나 띄워서) |

   둘 다 쓰면 같은 결과를 내야 한다 (FRED 가 예시 — 요청 파라미터는 함수 하나로 같이 쓴다).

   여러 fetcher 가 같이 쓰는 처리는 베이스 클래스가 아니라 `utils/` 의 함수로 둔다 (예: kosis `fetch_table` · `indicator_rows`). 베이스는 받아 오기가 어디서 도는지만 정한다:

   | 베이스 | target | 쓰는 곳 |
   |---|---|---|
   | `ApiFetcher` | server | HTTP API — `build_url` 또는 `aextract_data` (HTTP 는 `core.common.http` 로만) |
   | `LibraryFetcher` | server | 파이썬 라이브러리 (pykrx …) — import 는 extract 안에서 |
   | `ComputeFetcher` | server | 서버 계산 (QuantLib …) |
   | `LocalFetcher` | local | 서버에서 막히는 소스 (yahoo) — extract 는 exe 에서, 반환값은 JSON |
   | `DbFetcher` | db | 배치 적재 테이블 — 동기 `extract_data(…, db=세션)` |

   키는 `require_key(credentials, "<p>")` 로 꺼낸다. 표 전체 정보는 extract 가 `{"rows", "metadata"}` 로 내고 transform_data 가 `MetaResult` 로 감싼다.
3. **등록** — `providers/models/<p>/__init__.py` 에 `<p>_provider = Provider(name="<p>", ...)` 하나. 끝 — `Registry.from_package` 가 폴더를 찾는다 (pyproject · 목록 수정 없음, 폴더 이름 = provider 이름).
4. **테스트** — `core.common.http.amake_json_request` 를 가짜로 바꿔 녹화한 응답으로 (`tests/test_providers_kr.py` 참고).

import 규칙: 표준 모델은 모듈 경로로 직접 (`…core.standard_models.stock_quote import QuoteData`). 시계열은 표준 모델 하나(`series` — fred · ecos · kosis)를 같이 구현한다: `class EcosSeriesQueryParams(SeriesQueryParams)`, symbol 표기는 provider 마다 (`DGS10` · `722Y001/0101000` · `101/DT_1J22003/T/0`).

**가공은 세 곳 중 하나에 둔다** ([docs/TET.md](TET.md) 6장):

| 어디 | 무엇 |
|---|---|
| fetcher 의 extract | 간단한 가공 — 응답 꺼내기 · 합치기 · 정렬 · 거르기 · 기본값 · 그 소스만의 계산 |
| 가공용 Data `providers/process_models/<도메인>/<모델>.py` | 로직을 태우는 가공 — `__source__` (원본 표준 Data) + `__calc_dict__ = {"칸": 함수}`. 경로는 원본을 주는 provider 마다 저절로 생기고(`/api/data/yahoo/PricePerformance`), 원본이 local 이어도 가공은 서버에서 |

## 경로 — 저절로 생긴다 (손으로 선언하지 않는다)

```
providers/models/fred/__init__.py     fetcher_dict={"FredSeries": FredSeriesFetcher, …}   →  GET /api/data/fred/FredSeries
providers/models/ecos/__init__.py     fetcher_dict={"EcosSeries": EcosSeriesFetcher}       →  GET /api/data/ecos/EcosSeries
providers/process_models/stock/price_performance.py  PricePerformanceData               →  GET /api/data/yahoo/PricePerformance (원본을 주는 provider 마다)
```

- 모델 이름은 `fetcher_dict` 에 등록한 이름 그대로다. 표준 이름(`Series`)으로 묶은 경로는 없다.
- 앱이 뜰 때 Registry 를 훑어 경로마다 그 모델의 파라미터 · 선택지를 `/docs` 에 싣는다 (`app/api/data.py`). 새 모델은 등록하면 끝이다.
- 데이터가 아닌 API(로그인 · 메뉴 · 위젯 설정 · 저장소)는 `app/api/` 에 `router = APIRouter(...)` 파일을 두면 붙는다 (`include_routers`).

## 로컬 Fetcher — 서버에서 막히는 조회는 사용자 PC 가

`target=local` fetcher(yahoo)는 서버가 실행하지 않는다. 사용자 PC 의 `MarketPulseFetcher.exe`(`MarketPulsePlatform/worker`)가 실행한다.

```
화면 ──POST /user-token {fetcher 토큰, 백엔드}──▶ exe (127.0.0.1:8765)
exe  ──/ws/fetcher hello {토큰, 버전, 실행할 수 있는 모델}──▶ 서버 풀 (app/realtime)
조회 /api/data/yahoo/… ─▶ LocalExtractor ─▶ 그 사용자의 exe 로 request ─▶ make_query → run_extract ─▶ result
                                                                         서버가 transform_data(검증) 후 응답
```

- exe 가 없으면 `503 fetcher_offline`, 모델을 모르는 옛 exe 면 `fetcher_outdated`, 60초 안에 답이 없으면 `fetcher_timeout`.
- 키는 오가지 않는다. exe 가 실행하는 것은 등록된 local fetcher 뿐이다.
- 127.0.0.1:8765 는 `/health` 밖은 허용한 출처(`worker/local_api.py` `ALLOWED_ORIGINS`, 더하려면 `MP_FETCHER_ORIGINS`)만 부를 수 있다.
- exe 는 창 없이 트레이 아이콘으로 뜬다 (`worker/tray.py`) — 클릭하면 웹, 메뉴에 연결 상태 · 기록 폴더 · 종료.
- 개발: `python -m MarketPulsePlatform.worker` (`pip install -e ".[local]"`, 콘솔로 보려면 `--console`). 상태 · 기록은 `%APPDATA%\MarketPulseFetcher`.
- 빌드: `pyinstaller packaging/fetcher.spec`. 릴리스는 `worker.__version__` 을 올리고 `git tag v<버전> && git push origin v<버전>` — `release.yml` 이 테스트 → 빌드 → 실행 확인 → Release 에 exe 를 올린다.

## 배포 — main 에 push 하면 저절로

| 대상 | 무엇이 | 어떻게 |
|---|---|---|
| API 서버 (AWS Lightsail `/opt/marketpulse`) | `.github/workflows/deploy-backend.yml` | 테스트(`test.yml`) 통과 → 이미지 빌드 → `ghcr.io/yup2dev/marketpulse-platform:<sha>` → SSH 로 `docker compose` 의 app 만 교체 |
| 화면 (Vercel `frontend`, finance.dns-co.kr) | Vercel Git 연동 (yup2dev 계정의 Vercel GitHub 앱) | main push → 운영, 다른 브랜치 → 미리보기. 루트 폴더 `web`, `npm run build`. `VITE_API_URL` 은 Vercel 환경 변수 |

- 서버 배포는 `MarketPulsePlatform/**` · `pyproject.toml` · `Dockerfile` · `docker-compose.yml` 이 바뀐 push 에서만 돈다. 손으로는 Actions → Deploy Backend → Run workflow.
- 바꾸기 전에 DB 를 `data/marketpulse.db.bak-deploy-<시각>` 으로 백업한다 (최근 2개). 2분 안에 `/health/ready` (앱 DB `SELECT 1` 까지) 가 안 되면 이전 compose · 이미지로 되돌리고 실패로 끝난다.
- 저장소 시크릿: `SERVER_HOST` · `SERVER_USER` · `SERVER_SSH_KEY`. 이미지 저장소(ghcr) 는 `GITHUB_TOKEN` 을 쓴다.
- 서버의 `/opt/marketpulse/.env` (저장소에 두지 않는다): `SECRET_KEY` · `CORS_ORIGINS` · 운영자 키(`FRED_API_KEY` …, `.env.example`). DB 경로 · Redis · 쿠키 Secure 는 `docker-compose.yml` 이 정한다.
- 서버에는 `local` extra(yfinance) 를 넣지 않는다 — 사용자 PC exe 전용. 사용자 키도 서버에 두지 않는다.
- 기준 데이터(메뉴 · 코드 · 카탈로그)는 배포가 넣지 않는다 — 서버 DB 에 직접 적재한다 (위 '기준 데이터').
