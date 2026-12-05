"""유형별 중간 베이스 — 받아 오기가 어디서 · 무엇으로 도는지를 이름으로 밝힌다. provider 는 이 중 하나를 고른다.

    베이스           target   쓰는 곳
    ──────────────  ───────  ───────────────────────────────────────────────
    ApiFetcher      server   원격 HTTP API — HTTP 는 core.common.http 로만
    LibraryFetcher  server   파이썬 라이브러리가 받아 온다 (pykrx …) — 라이브러리는 extract 안에서 import
    ComputeFetcher  server   서버 계산 (네트워크 · 키 없음 — QuantLib …)
    LocalFetcher    local    서버에서 부르면 막히는 소스 (yahoo …) — 사용자 PC 의 exe 가 받아 온다
    DbFetcher       db       중앙 DB (배치가 적재한 테이블) — 동기 extract_data(…, db=세션)

베이스는 단계를 대신 구현하지 않는다 — TET 세 단계는 fetcher 마다 직접 쓴다.
키는 credentials 에서 require_key(credentials, "<provider>") 로 꺼낸다 (운영자 키도 이미 credentials 에 들어 있다).
"""
from typing import Any

from MarketPulsePlatform.core.abstract.fetcher import Fetcher, Q, R, Target


class ApiFetcher(Fetcher[Q, R]):
    """원격 HTTP API fetcher."""

    _intermediate_base = True


class LibraryFetcher(Fetcher[Q, R]):
    """파이썬 라이브러리로 받아 오는 fetcher — 보통 동기 extract_data (워커 스레드에서 돈다).

    라이브러리는 extract 안에서 import 한다 — 설치 안 된 환경에서도 앱은 뜨고, 그 모델만 실패한다.
    """

    _intermediate_base = True


class ComputeFetcher(Fetcher[Q, R]):
    """서버 계산 fetcher — 네트워크 · 키 없음."""

    _intermediate_base = True


class LocalFetcher(Fetcher[Q, R]):
    """사용자 PC 의 Fetcher(exe)에서 받아 오는 fetcher.

    exe 는 transform_query → extract_data 까지 하고 행을 서버로 돌려준다. transform_data(검증)는 서버가 한다.
    그래서
      - extract 의 반환값은 JSON 으로 보낼 수 있어야 한다 (dict · list · str · 숫자 · bool · None).
      - 무거운 라이브러리(yfinance …)는 extract 안에서 import 한다 — 서버는 그 라이브러리 없이 뜬다.
      - 키는 exe 로 보내지 않는다. 키가 필요한 소스면 exe 가 그 PC 의 저장소에서 읽는다.
    """

    _intermediate_base = True
    target = Target.LOCAL


class DbFetcher(Fetcher[Q, R]):
    """중앙 DB 에서 읽는 fetcher — 배치가 적재한 테이블을 조회만 한다.

        @staticmethod
        def extract_data(query, credentials, *, db, **kwargs):   # db = SQLAlchemy 세션, kwargs["user_id"] = 요청한 사용자 (없으면 None)
            return [row_to_dict(r) for r in db.query(TABLE).filter(...)]

      - kwargs["run_model"](provider, model, **params) → 행 — DB 의 정의 표가 어느 모델을 부를지 정할 때만 (산업 데이터셋).
        이 요청의 키 · 사용자 · 캐시로 등록 모델을 부른다. 위젯 게이트는 보지 않는다 (경로 입구에서 이미 봤다).

      - db 세션은 실행기(DbExtractor)가 열고 닫는다. fetcher 는 엔진 · 경로를 모른다 (설정은 app 에).
      - 동기 extract_data 만 쓴다 — 세션을 여는 것부터 닫는 것까지 워커 스레드 하나에서 돈다.
      - 세션 밖으로 ORM 객체를 내보내지 않는다 — dict 로 바꿔 돌려준다.
    """

    _intermediate_base = True
    target = Target.DB

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not cls._intermediate_base and cls._overrides("aextract_data"):
            raise TypeError(f"{cls.__name__}: DbFetcher 는 동기 extract_data(…, db=세션) 로 쓴다")
