"""worker — 사용자 PC 에서 도는 Fetcher(exe). (Phase 4 — 아직 비어 있다)

하는 일: 서버 /ws/fetcher 에 접속해 요청을 받으면 target=local fetcher 의 make_query → run_extract 를 돌려 행(JSON)을 돌려준다.
검증(transform_data) · 캐시는 서버가 한다.

의존 규칙: core.common · core.abstract · providers 만 import 한다. core.query · app 은 모른다 —
exe 에 FastAPI 가 실리지 않게 (tests/test_architecture.py 가 지킨다).
"""
