"""Quant — 분석 결과와 표준 데이터를 팩터 · 시그널 · 포트폴리오 · 리스크로 (아키텍처 v1.3.0 12.6).

    factors     팩터 · ML 점수 정의 (배치가 적재한 값을 꺼내는 법)
    signals     전략 점수 — 매수 후보 순위 (팩터 가중합 · ML 확률 · 대상 전부)
    overlay     매크로 조건 — 진입 · 청산 (언제 보유할지)
    strategies  전략 정의 (user_quant_strategies 행 · 검증 · 기본 제공)
    portfolio   포트폴리오 구성 — 종목 묶음 · 목표 비중 (동일 · 직접 · 시가총액 · 역변동성)
    risk        CAPM · 상관행렬
    panel       월별 패널 (배치 적재 — 팩터 z · ML 확률 · 다음 달 수익률 · 벤치마크)
    views       전략 기준 팩터 성과(IC · 분위 · 롱숏) · 기준월 순위
    errors      StrategyError · PortfolioError (→ 400)

Analysis(services/analysis)는 쓸 수 있고, Backtesting · command · 실행 계층(provider 조회)은 import 하지 않는다.
"""
