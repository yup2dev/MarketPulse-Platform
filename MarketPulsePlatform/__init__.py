"""MarketPulsePlatform — 데이터 조회 플랫폼.

층 (화살표 = import 해도 되는 방향. 거꾸로는 안 된다 — tests/test_architecture.py 가 지킨다)

    core.common  ←  core.abstract  ←  core.standard_models
                          ↑    ←  core.query  ←  app
                          ↑                          │
                      providers  ←───────────────────┘
                          ↑
                       worker (사용자 PC 의 fetcher.exe)

    core       플랫폼 공통 기반 — 특정 데이터 소스 · 웹 화면을 모른다
      common     오류 · 경고 · HTTP · 키 저장소 · 캐시 · 응답 봉투
      abstract   provider 가 상속하는 베이스 — QueryParams · Data · Fetcher(Target) · Provider
      standard_models  표준 모델 — 공통 파라미터 · 칸의 약속 (경로는 만들지 않는다)
      query      실행 — Registry · QueryExecutor(파이프라인 · 캐시) · 인터페이스 · 경로 자동 생성
    providers  데이터 소스 — 소스별 구현(models) · 가공용 Data(process_models). 경로는 이 둘에서만 생긴다
    app        웹 서버 — 설정 · 의존성 · 게이트웨이 · (실시간 · 위젯 · DB)
    worker     fetcher.exe — local target fetcher 의 extract 만 돌린다 (app · core.query 를 모른다)
"""
