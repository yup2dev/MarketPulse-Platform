"""worker — 사용자 PC 에서 도는 로컬 Fetcher (MarketPulseFetcher.exe).

  catalog     이 exe 가 실행할 수 있는 모델 — providers 의 target=local fetcher 전부
  runner      요청 하나 실행 — make_query → run_extract (검증 · 캐시는 서버가 한다). 키는 서버와 주고받지 않는다
  keys        이 PC 의 데이터 소스 키 (KIS 계좌 키 …) — Windows DPAPI 로 암호화해 사용자 폴더에. 서버로 보내지 않는다
  state       토큰 · 접속할 백엔드 · 웹 연동 스위치 (이 PC 의 사용자 폴더에 저장)
  link        서버 /ws/fetcher 접속 — 요청을 받아 runner 로 실행하고 답한다 (끊기면 다시 붙는다)
  local_api   127.0.0.1:8765 — 화면(web/src/common/api/localFetcher.js)이 부르는 /health · /link · /user-token · /keys · /shutdown
  __main__    exe 진입점

의존 규칙: core.common · core.abstract · providers 만 import 한다. core.query · app 은 모른다 —
exe 에 FastAPI 가 실리지 않게 (tests/test_architecture.py 가 지킨다).
"""
__version__ = "1.1.0"
