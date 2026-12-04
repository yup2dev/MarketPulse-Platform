---
name: mp-provider
description: MarketPulsePlatform 에 provider(데이터 소스)나 모델(fetcher)을 추가 · 수정할 때 쓰는 구조 가이드. ECOS 가 기준이다. "provider 추가", "새 데이터 소스 붙여줘", "fetcher 만들어줘", "○○ API 연동", "모델 추가", providers/models 아래 파일을 만들거나 고칠 때 먼저 읽는다.
---

# MarketPulsePlatform provider 구조 (ECOS 기준)

새 provider · 모델은 **`MarketPulsePlatform/providers/models/ecos/` 와 같은 꼴**로 만든다.
코드를 쓰기 전에 ECOS 세 파일을 먼저 읽고 그대로 따라 한다:

- `providers/models/ecos/__init__.py` — 등록
- `providers/models/ecos/series.py` — 모델 (클래스만)
- `providers/models/ecos/utils/helpers.py` — 함수

## 1. 폴더 꼴

```
providers/models/<p>/
├── __init__.py          Provider(...) 등록만. 함수 없음
├── <모델>.py            <P><Model>QueryParams · <P><Model>Data · <P><Model>Fetcher — 클래스만, 모듈 함수 없음
└── utils/
    ├── __init__.py      한 줄 docstring ("""<P> 도우미.""")
    └── helpers.py       이 provider 의 함수 전부 + URL · 코드표 · 선택지 상수
```

- 폴더 바로 아래 `.py` 는 `__init__.py` 와 **Fetcher 가 있는 모델 파일**만 둔다. HTTP 클라이언트 · 토큰 관리 · 파서 · 스키마처럼 Fetcher 가 없는 모듈은 `utils/` 로 간다.
  예: KIS 토큰 · REST 는 `kis/utils/helpers.py`, DB 테이블 정의는 `db/utils/schema.py`.
- 모델 파일에는 **모듈 수준 `def` 가 없다.** fetcher 안의 작은 중첩 함수(`async def one(...)`)는 괜찮다.
- helpers 의 함수 이름은 밑줄 없는 공개 이름이다 (`parse_symbol`, `build_url`, `response_rows`). 모델 파일이 import 해서 쓰기 때문이다.
- 상수 배치
  - URL, 오류 코드, 선택지(`CYCLE_CHOICES`), 코드 맵 → `helpers.py`
  - 그 모델 하나만 쓰는 기본값(`DEFAULT_YEARS`) → 모델 파일에 둬도 된다
- `tests/test_conventions.py::test_provider_layout_like_ecos` 가 이 꼴을 검사한다.

## 2. helpers.py 에 넣는 것 (ECOS 예)

| 종류 | ECOS 함수 |
|---|---|
| 파라미터 검사 · 해석 | `parse_symbol` · `split_symbols` (QueryParams `field_validator` 에서 부른다) |
| 요청 만들기 | `build_url(query, symbol, api_key)` · `period_str` · `years_ago` |
| 응답 해석 · 오류 코드 → 예외 | `response_rows(response)` (데이터 없음은 `[]`, 키 오류는 `UnauthorizedError`, 그 밖은 `UpstreamError`) |
| 값 정규화 | `parse_period` · `to_float` (Data `field_validator` 에서 부른다) |
| 행 다듬기 | `item_name(row)` |

- 맨 위 docstring 에 무엇을 하는지와 공식 문서 URL 을 적는다.
- HTTP 는 원칙적으로 모델 파일의 extract 에서 한다 (`http.amake_json_request`).
  - 토큰 · 호출 제한 세마포어처럼 상태가 있는 HTTP 만 helpers 에 한 곳으로 둔다. 예: KOSIS `fetch_rows`, KIS `kis_get`.
- 다른 provider 의 helpers 를 import 하지 않는다. 같은 provider 의 모델 파일끼리 함수를 나눠 쓸 때만 helpers 를 쓴다.

## 3. 모델 파일 템플릿 (ECOS `series.py` 꼴)

```python
"""<소스> <무엇> — <한 줄 설명>. 표준 모델 <Model> 의 <p> 구현.

공식 문서: <URL>
  요청: <엔드포인트 · 파라미터>
  응답: <응답 꼴>, 오류는 <오류 꼴>
받아 오기: <extract 가 하는 간단한 가공 — 나누기 · 합치기 · 붙이기 · 경고>
"""
from typing import Any, Literal, Optional

from pydantic import Field, field_validator

import MarketPulsePlatform.core.common.http as http
from MarketPulsePlatform.core.abstract import ApiFetcher
from MarketPulsePlatform.core.common import require_key
from MarketPulsePlatform.providers.models.<p>.utils.helpers import (...)
from MarketPulsePlatform.core.standard_models.<모델> import <Model>Data, <Model>QueryParams


class <P><Model>QueryParams(<Model>QueryParams):
    """<P> <Model> Query."""

    __alias_dict__ = {"symbol": "<소스 파라미터 이름>"}          # 표준 이름 → 소스 이름 (필요할 때만)
    __json_schema_extra__ = {"cycle": {"choices": CYCLE_CHOICES}}   # 화면 힌트

    cycle: Literal["D", "M", "Q", "A"] = Field(default="M", description="...")   # 소스 고유 파라미터

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbols(cls, v: Any) -> str:
        return ",".join(split_symbols(v))                # 검사 로직은 helpers


class <P><Model>Data(<Model>Data):
    """<P> <Model> Data."""

    __alias_dict__ = {"date": "TIME", "value": "DATA_VALUE"}   # 표준 이름 → 소스 키

    stat_name: Optional[str] = Field(default=None, description="...")   # 이 provider 만 주는 칸

    @field_validator("date", mode="before")
    @classmethod
    def _period(cls, v: Any) -> Optional[date]:
        return parse_period(v)                           # 값 정규화도 helpers


class <P><Model>Fetcher(ApiFetcher[<P><Model>QueryParams, list[<P><Model>Data]]):
    """<P> <Model> Fetcher."""

    @staticmethod
    def transform_query(params: dict[str, Any]) -> <P><Model>QueryParams:
        return <P><Model>QueryParams(**params)          # 기본값 채우기 정도만 (예: 기간 비면 최근 10년)

    @staticmethod
    async def aextract_data(query: <P><Model>QueryParams, credentials: Optional[dict[str, str]], **kwargs: Any) -> list[dict[str, Any]]:
        api_key = require_key(credentials, "<p>")
        response = await http.amake_json_request(build_url(query, api_key), timeout=20)
        return response_rows(response)                   # 간단한 가공은 여기서 끝낸다

    @staticmethod
    def transform_data(query: <P><Model>QueryParams, data: list[dict[str, Any]], **kwargs: Any) -> list[<P><Model>Data]:
        return [<P><Model>Data.model_validate(d) for d in data]
```

### TET 규칙 (`tests/test_conventions.py` 가 지킨다)
- 세 단계(`transform_query` · `extract_data` 또는 `aextract_data` · `transform_data`)를 fetcher 클래스에 **직접 `@staticmethod` 로** 쓴다. `compute` 는 쓰지 않는다.
- `transform_data` 는 한 줄이고, 꼴은 둘 중 하나다:
  - `return [<Data>.model_validate(d) for d in data]`
  - `return MetaResult(result=[<Data>.model_validate(d) for d in data["rows"]], metadata=data["metadata"])` (표 전체 정보가 있을 때)
- 나누기 · 합치기 · 정렬 · 거르기 · 소스만의 계산 · 경고(`add_warning`)는 모두 extract 에서 한다.
- 로직을 태우는 가공은 fetcher 밖에서 한다.
  - 여러 provider 에 쓰는 파생 값 → `providers/process_models/` 의 ProcessData
- 베이스 클래스로 target 을 고른다. 공통 로직을 중간 베이스 클래스로 만들지 않고 helpers 함수로 둔다.

| 베이스 | 어디서 도는가 | 쓰는 곳 |
|---|---|---|
| `ApiFetcher` | 서버 | 외부 HTTP API |
| `LibraryFetcher` | 서버 | pykrx 같은 라이브러리 |
| `ComputeFetcher` | 서버 | 외부 호출 없는 계산 (QuantLib) |
| `LocalFetcher` | 사용자 PC 의 exe | yfinance 처럼 exe 에만 있는 것 — 키는 보내지 않는다 |
| `DbFetcher` | 서버 | 중앙 DB — 동기 `extract_data(…, db=세션)` 만 |

## 4. 표준 모델 먼저

`core/standard_models/<모델>.py` 를 확인한다.

- 이미 있으면 **재사용**한다. 같은 표준을 상속한 provider 경로들은 표준 칸을 똑같이 준다 — 화면은 provider 를 바꿔도 깨지지 않는다.
  - 예: `SeriesData` 는 FredSeries · EcosSeries · KosisSeries 가 같이 상속한다.
  - 시계열은 세로형이다: `date · symbol · value · name · unit`.
  - symbol 표기는 provider 가 정한다: ECOS `통계표/항목`, KOSIS `기관/통계표/항목/분류`.
- 새로 만들 때 표준에 두는 것
  - 표준에는 **어느 provider 가 선택돼도 공통으로 갖는 칸 · 파라미터만** 둔다. 한 provider 만 주는 것은 그 provider 의 Data · QueryParams 에 둔다.
  - provider 를 전제한 기본값(`curr="USD"`)을 두지 않는다.
  - 필드 이름으로 `provider` · `request` · `ctx` 는 쓰지 않는다.
- 경로는 손으로 만들지 않는다. `fetcher_dict` 에 등록한 이름 그대로 `/api/data/<p>/<등록 이름>` 이 앱이 뜰 때 생긴다
  (`app/api/data.py`). 예: `/api/data/fred/FredSeries` · `/api/data/ecos/EcosSeries`.
  - 등록 이름이 곧 경로다 (FredSeries · EcosSeries · EquityHistorical …). 표준 이름(`Series`)으로 여러 provider 를 묶은 경로는 없다.
  - 모델의 파라미터 · 선택지가 그대로 `/docs` 에 나간다. 그래서 모든 필드에 `description` 을 쓰고, 선택지는 `__json_schema_extra__` 로 준다.
  - 라우터 파일 · 목록 · 테스트 목록을 고치지 않는다.

## 5. 등록 (새 provider 일 때)

1. `providers/models/<p>/__init__.py`

   ```python
   """<P> provider — <한 줄 설명>."""
   from MarketPulsePlatform.core.abstract import Provider
   from MarketPulsePlatform.providers.models.<p>.<모델> import <P><Model>Fetcher

   <p>_provider = Provider(
       name="<p>",
       description="...",
       website="...",
       credentials=["api_key"],              # 실제 키 이름은 <p>_api_key (환경 변수 <P>_API_KEY)
       fetcher_dict={"<등록 이름>": <P><Model>Fetcher},   # 키 = 경로 이름 그대로 → /api/data/<p>/<등록 이름>
       cache_ttl=6 * 60 * 60,                # 선택 — 실제 캐시는 CACHE_PROVIDERS 에 있을 때만
   )
   ```
   이것으로 등록 끝 — `Registry.from_package` 가 `providers/models/` 의 폴더마다 Provider 하나를 찾는다.
   pyproject · 목록을 고치지 않는다. 규칙: 폴더 이름 = `Provider(name=...)`, `__init__.py` 에 Provider 는 하나.
2. `tests/test_app.py::test_providers_catalog` · `tests/test_query.py::test_registry_from_package_finds_every_provider_folder` 의 provider 목록 갱신

## 6. 테스트 · 확인

- `tests/test_providers_kr.py` 처럼 `http.amake_json_request` 를 monkeypatch 해서 네트워크 없이 테스트한다. 다음 경우를 넣는다:
  - 정상 행 (별칭 · 값 정규화 확인)
  - 요청 URL · 파라미터
  - 데이터 없음 → `EmptyDataError`
  - 키 오류 → `UnauthorizedError`
  - 키 없음 → `MissingCredentialError`
  - 잘못된 파라미터 → 422
- helpers 의 순수 함수는 직접 단위 테스트한다.
- 마지막에 전체를 돌린다: `python -m pytest -q` (관례 · 폴더 꼴 테스트 포함).
- 문서
  - 표준 모델을 새로 만들었거나 칸이 바뀌었으면 `docs/TET.md` 의 표준 모델 표를 고친다.
  - provider 를 추가했으면 README 의 provider 목록을 고친다.

## 금지
- 모델 파일 · `__init__.py` 에 모듈 함수 두기
- provider 폴더 바로 아래에 Fetcher 없는 모듈(`rest.py`, `common.py`, `schema.py` …) 두기
- `transform_data` 에서 가공하기
- 표준 모델에 한 provider 만의 칸 넣기
