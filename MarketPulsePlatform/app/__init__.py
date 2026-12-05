"""웹 서버 — core 를 FastAPI 에 잇는다. 플랫폼 규칙(파이프라인 · 캐시 정책 · 경로 규칙)은 core 에 있고 여기는 조립만 한다.

    settings.py   환경 변수 → Settings (한 곳에서만 읽는다)
    deps.py       조립 — 레지스트리 · 캐시 · 실행기 · 키 저장소 · 요청 컨텍스트
    main.py       앱 — 오류 응답 · 라우터 자동 등록 · 모델 경로 자동 생성
    api/          일반 경로 (게이트웨이 · provider 목록) — 파일만 두면 붙는다
    process/      command (여러 조회를 합치는 계산) — 파일만 두면 /api/<파일 이름> 으로 붙는다
    realtime/     로컬 Fetcher(exe) 연결 — 사용자별 워커 풀 · LocalBridge 구현 (/ws/fetcher 는 api/fetcher.py)
    db/           DB 세션 — DbExtractor 의 세션 공장 (Phase 5)
    widgets/      위젯 유형 · 매핑 · 사용자 위젯 · 호출 게이트 (Phase 6)
"""
