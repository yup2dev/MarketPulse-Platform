"""DB 세션 공장 — 데이터 DB(조회 전용)와 앱 DB(사용자 · 위젯 · 메뉴 · 기준 정보). 운영은 둘이 같은 파일이다.

    make_session_factory(url)       DATABASE_URL — db provider 가 읽는 데이터. 조회 전용
        sqlite:////opt/marketpulse/data/marketpulse.db    (운영 — Lightsail)
    make_app_session_factory(url)   APP_DATABASE_URL (비우면 DATABASE_URL) — 사용자 · 위젯 · 메뉴 테이블 (app/db/orm)
        sqlite://  (빈 주소)  메모리 DB — 테스트용. 연결 하나를 같이 쓴다 (StaticPool)

표가 하나도 없는 빈 DB 에서만 orm 대로 표를 만든다 (create_all). 있는 DB 의 스키마는 건드리지 않는다.
기준 정보(공통 코드 · 메뉴 · provider 표시 정보 · 퀀트 카탈로그 · 기본 제공 위젯 …)는 코드에 없다 — DB 에 직접 적재한다.
조회 전용 세션은 autoflush 를 끄고, DbExtractor 가 요청마다 열고 닫는다.

파일 SQLite 는 연결마다 WAL · busy_timeout 을 켠다 (_sqlite_pragmas). 배치 sync 가 한 트랜잭션으로 크게 쓰는 동안에도
읽기는 막히지 않고, 쓰기 경합은 바로 "database is locked" 로 끝나지 않고 BUSY_TIMEOUT_MS 까지 기다린다.
WAL 은 DB 파일에 남는 설정이라 서버의 sqlite3 · 배치 적재 스크립트도 같은 방식으로 연다 (같은 호스트 안이라 안전하다).
"""
import logging
import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

log = logging.getLogger(__name__)

#: 쓰기 잠금을 기다리는 최대 시간 (밀리초)
BUSY_TIMEOUT_MS = 5000


def _is_file_sqlite(url: str) -> bool:
    parsed = make_url(url)
    return parsed.get_backend_name() == "sqlite" and parsed.database not in (None, "", ":memory:")


def _sqlite_pragmas(engine: Engine) -> None:
    """새 연결마다 busy_timeout 먼저(WAL 전환이 잠금을 기다릴 수 있게), 그다음 WAL."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn: Any, _record: Any) -> None:
        cur = dbapi_conn.cursor()
        try:
            cur.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            try:
                cur.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError as exc:   # 처음 바꿀 때만 잠금이 필요하다 — 배치 적재 중이면 다음 연결이 다시 한다
                log.warning("WAL 전환 보류: %s", exc)
        finally:
            cur.close()


def make_session_factory(url: str) -> sessionmaker:
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False   # 세션은 워커 스레드에서 열린다
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    if _is_file_sqlite(url):
        _sqlite_pragmas(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def make_app_session_factory(url: str) -> sessionmaker:
    from MarketPulsePlatform.app.db.orm import Base

    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        kwargs["connect_args"] = {"check_same_thread": False}
        if parsed.database in (None, "", ":memory:"):
            kwargs["poolclass"] = StaticPool
        else:
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **kwargs)      # SQLite 외래키는 켜지 않는다 (삭제 연쇄는 ORM cascade)
    if _is_file_sqlite(url):
        _sqlite_pragmas(engine)
    if not inspect(engine).get_table_names():          # 빈 DB 에서만 — 있는 DB 의 스키마는 건드리지 않는다
        Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)
