# Plan: TET 데이터 플랫폼 확장 — 자동 URL · 실행 위치(server/local/db) · 서버 계산 · Redis 캐시 · 위젯 매핑

**Source**: 대화 요구사항 (2026-11-30)
**Complexity**: Large
**Status**: 진행 중 (2026-11-30) — Phase 1 · 2 · 3 완료, Phase 5 일부(DbFetcher · DbExtractor · app/db/session.py · db provider). ecos · kosis · krx · kis(REST) · quantlib · db provider 이식. 2026-12-03 Phase 6(위젯 · JWT) 구현. 남음: Phase 0(커밋) · 4(local exe · kis WebSocket)
**결정 (추천안 적용)**: JWT 로그인 (2026-12-03, X-User-Id 폐지) · SQLAlchemy(SQLite/PostgreSQL) · PyInstaller · `/api/{도메인}/{모델}?provider=` · 백엔드만 · FRED 6시간

## Summary

OpenBB `openbb_platform` 의 **구조**(TET 파이프라인, `QueryParams` / `Data` 추상화, provider 레지스트리)을 따른다 (2026-12-03 클린룸 규칙 폐지 — OpenBB · index_analyzer 코드를 참고 · 이식해도 된다).
표준 모델마다 URL 이 자동으로 생기고, fetcher 는 실행 위치(`server` / `local` / `db`)를 선언하며,
서버 계산이 필요한 조회는 `transform_query → extract → (서버)compute → transform_data` 로 흐른다.
허용된 provider(예: FRED)의 서버 조회는 Redis 캐시를 먼저 보고, 위젯은 유형 · 데이터 · 검색 조건 매핑이 완성된 것만 사용자가 등록할 수 있다.

## Requirements

| # | 요구 | 현재 |
|---|---|---|
| 1 | 라우터 등록 없이 URL 자동 생성 | command 는 자동(`include_routers`), 데이터는 범용 `/api/data/{p}/{m}` 뿐 |
| 2 | 서버 계산: transform → extract → 서버 계산 → transform | 계산 단계 없음 |
| 3 | Fetcher 옵션 `local` / `server` / `db`. local = 사용자 PC 의 `fetcher.exe` 가 WebSocket 으로 받아 실행 (yahoo 같은 서버 차단 우회) | 전부 서버 실행 |
| 4 | 위젯 유형 등록 + (위젯 ↔ 데이터 ↔ 검색 조건) 매핑 완성 시에만 사용자별 위젯 등록 | 없음 — 설계는 MarketPulse(`index_analyzer`) |
| 5 | 허용받은 키의 provider(FRED 등)는 서버에서 Redis 캐시 — 캐시 히트 먼저, 없으면 조회 | 캐시 없음 |

## Patterns to Mirror

| Category | Source | Pattern |
|---|---|---|
| Naming | `MarketPulsePlatform/providers/models/fred/series.py` | `<P><Model>QueryParams` · `<P><Model>Data` · `<P><Model>Fetcher`, 표준 모델은 `core/standard_models/<모델>.py` (도메인 폴더 없음) |
| Errors | `MarketPulsePlatform/core/common/errors.py`, `app/main.py:17` | `MpError(status_code)` → `{"detail": exc.to_body()}` |
| Warnings | `MarketPulsePlatform/core/common/warning_ctx.py` | `add_warning` / `collect_warnings()` |
| HTTP | `MarketPulsePlatform/core/common/http.py` | `amake_json_request` 한 곳 |
| Auto-register | `MarketPulsePlatform/core/query/router.py:58` | `include_routers` — 패키지를 훑어 모듈 이름으로 prefix |
| Execution | `MarketPulsePlatform/core/query/executor.py:21` | fetcher 찾기 → 키 거르기 → 경고 수집 → `MpResponse` |
| Tests | `tests/conftest.py` | `http.amake_json_request` monkeypatch + `TestClient`, 네트워크 없음 |
| Logging | — | **기존 패턴 없음.** 이번에 `logging.getLogger(__name__)` 로 처음 정한다 |
| Widget 정의 | `index_analyzer/.../mp_web/builtin_widgets/*.json`, `routes/user_widgets.py` | 설계 · 데이터 형식 참고 |

## Pipeline (최종 모습)

```
요청 /api/{도메인}/{모델}?provider=fred&...
  → [게이트] 위젯에 등록된 (provider, model) 인가 (off / log / enforce)
  → [서버] transform_query                 ← 별칭 정규화 · 검증
  → [서버] 캐시 조회 (cacheable 일 때만)    ── hit → MpResponse (extra.cache = "hit")
  → [target] extract
        server : aextract_data / extract_data (지금과 같음)
        local  : 그 사용자의 fetcher.exe 로 WebSocket 위임 → 원본만 받음
        db     : 중앙 DB 조회
  → [서버] acompute                         ← 서버에서만 하는 계산 (기본: 그대로 통과)
  → [서버] transform_data                   ← 표준 Data 행
  → [서버] 캐시 저장 (cacheable 일 때만)
  → MpResponse
```

## Phases / Tasks

### Phase 0 — 출발점 정리 (S)
- **Action**: 미커밋 상태인 `src/` → `MarketPulsePlatform/` 이동 커밋.
- **Validate**: `pytest` 통과.

### Phase 1 — 실행 위치 · 서버 계산 (M) — 요구 2, 3
- **Action**
  - `core/abstract/fetcher.py` UPDATE: `target: ClassVar[Literal["server","local","db"]] = "server"`, 선택 훅 `acompute(query, raw, **kw)` (기본은 그대로 반환).
  - `core/query/extract.py` CREATE: `ServerExtractor` · `LocalExtractor` · `DbExtractor` — `target` 으로 고른다.
  - `core/query/executor.py` UPDATE: 위 파이프라인 순서. extract 만 target 별, 나머지는 서버.
  - `core/common/errors.py` UPDATE: 응답에 `code` 추가 — `fetcher_offline` 503 · `fetcher_timeout` 503 · `fetcher_outdated` 503 · `api_not_registered` 404 (MarketPulse 화면이 code 로 분기).
- **Mirror**: `Fetcher.fetch_data` 의 단계 분리, `MpError` 하위 클래스 방식.
- **Validate**: `tests/test_pipeline.py` — target 별 extract 선택 · compute 순서 · compute 오류 처리.

### Phase 2 — Redis 캐시 (M) — 요구 5
- **대상**: 허용 목록에 있는 provider 의 **서버 조회만** (`target="server"`). local(사용자 PC 결과) · db(이미 DB) 는 캐시하지 않는다.
- **Action**
  - `core/abstract/provider.py` UPDATE: `cache_ttl: Optional[int]` (provider 기본), fetcher 에서 `cache_ttl` 로 덮어쓰기 가능.
  - 허용 목록: 설정 `CACHE_PROVIDERS=fred,...` — provider 가 `cache_ttl` 을 선언해도 허용 목록에 없으면 캐시 안 함.
  - `core/common/cache.py` CREATE: `Cache` 인터페이스 + `RedisCache`(redis.asyncio) + `NullCache`.
  - **캐시 키**: `mp:v1:{provider}:{model}:{sha256(정규화된 query JSON)}` — `transform_query` **이후** 값으로 만든다 (별칭 `symbol`/`series_id` 가 같은 키가 됨). **키(credential) 값은 캐시 키에 넣지 않는다.**
  - **저장 값**: `transform_data` 이후 행 + 경고 (JSON). 빈 결과는 짧은 TTL 로 저장하거나 저장 안 함 (기본: 저장 안 함).
  - `executor.py` UPDATE: transform_query 직후 조회 → hit 이면 바로 반환, miss 면 조회 후 저장. 응답 `extra.cache = "hit" | "miss"`.
  - **동시 요청 몰림 방지**: 같은 키 miss 가 동시에 오면 `SET NX` 잠금으로 한 요청만 조회, 나머지는 잠깐 기다렸다 캐시 재조회.
  - **Redis 장애**: 캐시를 건너뛰고 원본 조회 (오류로 올리지 않음) + 경고 로그.
  - 강제 갱신: 운영자용 `cache=refresh` 파라미터 (관리자만).
  - `app/deps.py` UPDATE: `REDIS_URL` 없으면 `NullCache`.
- **Validate**: `tests/test_cache.py` (`fakeredis`) — hit/miss · 별칭이 같은 키 · 허용 목록 밖은 캐시 안 함 · local/db 는 캐시 안 함 · Redis 장애 시 원본 조회 · 동시 miss 시 원본 1회.

### Phase 3 — 모델별 URL 자동 생성 (M) — 요구 1
- **Action**
  - 경로는 command 로 선언 (2026-12-02 결정 — 폴더 구조로 경로를 만들지 않는다): `app/api/<도메인>.py` 의 `@router.command(model="<모델 이름>" | process=<가공 Data>)` 가 파라미터 조립(표준 + provider 선택지 + 전용) · 키 주입 · 디스패치(`ModelQuery.execute`) · 봉투 · 경로 등록을 한다 (`core/query/router.py` · `provider_interface.py`). command 는 모델당 하나, `ProviderInterface` 가 fetcher_dict 를 모델 이름으로 묶어 provider 선택지를 만든다 — fetcher_dict 키 = 표준 이름 (db EquityQuote→Quote 등 10개 키 변경). `model_routes.py` · `app/process` 삭제.
  - 표준 `QueryParams` 필드 → OpenAPI 쿼리 파라미터. `provider` 선택지 = 그 표준 모델을 구현한 provider.
  - command 경로와 충돌하면 시작 시 실패.
  - `app/main.py` UPDATE: `include_routers` 와 함께 자동 경로 생성.
  - `/api/data/{p}/{m}` 은 위젯 카탈로그 · schema 용으로 유지.
- **Validate**: `tests/test_auto_routes.py` — provider 추가 시 경로 생성 · 충돌 시 실패 · `/openapi.json` 에 파라미터.

### Phase 4 — 로컬 Fetcher exe (L) — 요구 3
- **Action**
  - `worker/wire.py` CREATE (서버 · exe 공용): `hello{protocol, version, pairs}` · `request{id, provider, model, query}` · `response{id, ok, raw | error{code,message}}` · `ping/pong`.
  - `app/realtime/fetcher_pool.py` CREATE: `/ws/fetcher` (PC → 서버로 접속, 사용자 인증). 사용자별 연결, 그 사용자 exe 로만 위임. **서버 대신 실행 없음.** offline / timeout / outdated / remote error 구분.
  - `worker/` CREATE: exe 본체 — `target="local"` fetcher 의 extract **만** 실행(허용 목록), 원본만 반환. 재접속(점증 대기), 로그 `~/.marketpulse_fetcher/`.
  - `providers/models/yahoo/` CREATE: `EquityHistorical` (`target="local"`), yfinance 공식 문서만 보고 작성.
  - `tools/build_fetcher.py` CREATE → `dist/MarketPulseFetcher.exe`.
  - 서버 프로세스가 여러 개면: exe 연결을 가진 프로세스로 요청을 넘기는 **Redis pub/sub 중계** (Phase 2 의 Redis 재사용).
- **Validate**: `tests/test_fetcher_pool.py` — `TestClient.websocket_connect` 가짜 워커로 정상 · offline · timeout · outdated.

### Phase 5 — DB target (M)
- **Action**: `DbFetcher` 베이스 + `providers/models/db/` (provider 이름 `db`, 같은 표준 모델에 yahoo 와 db 를 함께 단다). SQLAlchemy 세션 의존성.
- **Validate**: SQLite 메모리 DB 테스트.

### Phase 6 — 위젯 유형 · 매핑 · 사용자 위젯 (L) — 요구 4 ✅ (2026-12-03)
- **한 것**: JWT(`app/auth.py`, `api/auth.py`) · 앱 DB(`db/models.py`, create_all) · 카탈로그 자동 생성(`core/query/widget_catalog.py` — command × provider,
  그 provider 의 QueryParams · Data 를 바로 읽음) · 매핑 완성 검사(`app/widgets/validate.py`) · 기본 위젯 파일(`app/widgets/builtin/*.json`, DB 에 넣지 않음) ·
  게이트(`app/widgets/gate.py`, 열쇠 (provider, data), Router 입구 + 게이트웨이) · 테스트 `test_auth.py` · `test_widgets.py` · `test_widget_catalog.py`.
- **차이**: 기본 위젯은 DB 행이 아니라 파일 그대로 (사용자 설정만 `widget_prefs`). params · fields · screens 는 JSON 칸. Alembic 은 아직.

- **Action**
  - 테이블: `widget_type`(table · lines · bar · kv … 관리자만 수정), `widget`(기본 = `user_id` NULL / 사용자) — `provider` · `model` · `view_type` · `params[]`(`param_name`, `bind_type`: 고정 / 화면 변수 / 사용자 입력, `param_value`) · `fields[]`(`field_name`, role, label, format) · `screens[]`, `widget_pref`.
  - **매핑 완성 검사** (통과해야 사용자 추가 가능): 유형 지정 · (provider, model) 존재 · 필수 QueryParams 모두 바인딩 · fields 가 행 schema 에 존재.
  - `app/api/widgets.py` CREATE (자동 등록): `/api/widgets/types` · `/catalog`(레지스트리에서 생성) · `/builtin` · 사용자 CRUD · `/prefs`.
  - 기본 위젯: MarketPulse `builtin_widgets/*.json` 형식 그대로 읽기.
  - **호출 게이트**: 자동 경로 + 게이트웨이. 허용 = 기본 위젯 + 코드 위젯 + 그 사용자 위젯. 모드 off / log / enforce, local target 은 처음부터 enforce.
- **Validate**: `tests/test_widgets.py` — 매핑 미완성 거부 · 게이트 404 `api_not_registered` · 사용자 간 격리.

## Dependencies

```
0 → 1 → 2 (캐시) → 3 (자동 URL)
      ├→ 4 (local, Redis 중계는 2 이후) ─┐
      └→ 5 (db)                          ├→ 6 (위젯 · 게이트, 사용자 식별 필요)
```
새 라이브러리: `redis>=5`(asyncio), `fakeredis`(dev), `sqlalchemy>=2`, `websockets`(exe), `yfinance`(exe 전용), `pyinstaller`(빌드)

## Validation

```powershell
.venv\Scripts\python -m pytest
```

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Yahoo 이용약관 — exe 로 서버 차단 우회는 상업 서비스면 약관 위반 소지 | Medium-High | 개인용 / 서비스 여부 결정. 서비스면 유료 공식 API 를 `server` target 대안으로 |
| 캐시 공유 — 운영자 키로 받은 데이터를 사용자 간에 나눠 주는 것이 provider 약관상 허용되는지 | Medium | provider 별 약관 확인 후에만 `CACHE_PROVIDERS` 에 넣는다 (허용 목록 방식의 이유) |
| 캐시가 오래된 값 제공 | Medium | 모델별 TTL (일별 지표는 길게, 시세는 짧게/안 함), 관리자 `cache=refresh` |
| exe 보안 — 서버가 사용자 PC 에 요청 | Medium | 허용 목록 fetcher 만 실행, 인증된 연결만, 서버 주소 고정 |
| exe 배포 — 백신 오탐 · SmartScreen · 업데이트 | Medium | 코드 서명, `hello` 버전으로 `fetcher_outdated` 안내 |
| 서버 프로세스 여러 개일 때 exe 연결 위치 불일치 | Medium | Redis pub/sub 중계 (Phase 4) |
| 큰 원본 데이터 WebSocket 전송 | Low | 압축 · 크기 상한 |
| 자동 경로 증가 · 충돌 | Low | 도메인 태그, 충돌 시 시작 실패 |

## Open Decisions (승인 전에 정할 것)

1. **사용자 식별** — JWT 로그인을 지금 붙일지, Phase 6 전까지 `X-User-Id` 헤더 유지할지.
2. **DB** — 개발 SQLite / 운영 PostgreSQL + SQLAlchemy + Alembic 으로 갈지.
3. **exe 빌드** — PyInstaller 단일 exe(추천, 간단) vs Rust 런처 + 내장 Python(MarketPulse 방식).
4. **URL 형태** — `/api/{도메인}/{모델}?provider=` (표준 모델당 경로 하나) 로 갈지.
5. **범위** — 백엔드 API 까지만, 화면(MarketpulseWeb) 연결은 별도로 할지.
6. **캐시 기본 TTL** — 예: FRED 일별 시계열 6시간, 빈 결과 저장 안 함 — 이 기본값으로 갈지.

## Acceptance

- [ ] 모든 Phase 완료
- [ ] `pytest` 통과 (네트워크 · 실제 Redis 없이)
- [ ] 패턴을 따름 — 새로 발명하지 않음
