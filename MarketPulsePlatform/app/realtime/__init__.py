"""실시간 — 사용자 PC 의 Fetcher(exe) 연결. (Phase 4 — 아직 비어 있다)

할 일
  - /ws/fetcher : exe 가 사용자 인증을 들고 먼저 접속한다 (PC → 서버, 방화벽 설정 불필요)
  - 사용자별 연결 목록 — hello(protocol · version · 실행 가능한 (provider, model))로 등록
  - core.query.LocalBridge 구현 → app.deps 에서 LocalExtractor(bridge=...) 로 꽂는다
  - 실패 구분: FetcherOfflineError · FetcherTimeoutError · FetcherOutdatedError · 원격 실행 오류
  - 서버 프로세스가 여러 개면 연결을 가진 프로세스로 Redis pub/sub 중계
"""
