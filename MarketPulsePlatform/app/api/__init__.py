"""경로 — 파일마다 모듈 수준 `router`(APIRouter) 를 두면 앱이 뜰 때 붙는다 (include_routers). 목록을 손으로 쓰지 않는다.

    data                                     /api/providers · /api/data/{provider}/{모델} — 등록된 모델마다 경로가 저절로 생긴다
    auth                                     가입 · 로그인(JWT) · 내 정보 (/api/auth/*)
    user_widgets · workspace · menu          위젯 정의 · 화면 배치 · 메뉴
    strategies · backtest_lab                전략 · 퀀트 포트폴리오 저장 · 백테스트 랩 저장소
    admin                                    관리자 쓰기 작업 (/api/admin/*)
"""
