"""DB — 세션 공장. (위젯 · 사용자 테이블은 Phase 6 에서 여기 더한다)

    session.py   make_session_factory(url) — DATABASE_URL → SQLAlchemy sessionmaker
                 app.deps 가 DbExtractor(session_factory=...) 로 꽂는다 → target=db fetcher 가 extract_data(…, db=세션) 로 받는다
"""
