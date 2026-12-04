"""기준 정보 — 코드에 두지 않고 DB 행으로 관리하는 목록 (DB 에 직접 적재한다).

    common_codes            공통 코드 — 위젯 설정 화면의 선택지(그리는 방식 · 필드 자리 · 셀 종류 …),
                            화면 변수(SCREEN_VAR), 키 입력 칸 이름(CREDENTIAL_FIELD)
    quant_factor_catalog    퀀트 재료 — 팩터 · ML 모델 · 매크로 지표 · 벤치마크 · 유니버스 (category 로 나눈다)

값을 더하거나 고치는 것은 행으로 한다. 서버는 이 표의 값으로 검증하고, 화면은 같은 값을 받아 선택지를 그린다.
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Index, Integer, String, Text

from .base import Base


class CommonCode(Base):
    """(code_group, code) → 이름. attr 는 그룹마다 뜻이 있는 보조 값 (RENDERER: table · chart · kv 중 매핑 꼴)."""

    __tablename__ = 'common_codes'

    code_group = Column(String(30), primary_key=True)
    code = Column(String(50), primary_key=True)
    name = Column(String(200), nullable=False)
    attr = Column(String(50))
    sort_seq = Column(Integer, nullable=False, default=0)
    use_yn = Column(String(1), nullable=False, default='Y')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class QuantFactorCatalog(Base):
    """퀀트 재료 목록.

    category  factor (패널의 팩터 z 열) · model (패널의 p_<key> 열) · macro (패널의 '^' 지표, sub = rate | price)
              · benchmark (패널의 '^' 지수 또는 equal) · universe (패널의 universe 값)
    key       패널의 열 이름 · 코드. name 이 화면 이름, desc 가 설명. 분류 안에서 하나 (^SOX 는 매크로 지표이자 벤치마크)
    """

    __tablename__ = 'quant_factor_catalog'
    __table_args__ = (
        Index('ux_quant_factor_catalog_category_key', 'category', 'key', unique=True),
        Index('ix_quant_factor_catalog_category', 'category'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(50), nullable=False)
    name = Column(String(100), nullable=False)
    name_ko = Column(String(100))
    category = Column(String(30), nullable=False)
    sub = Column(String(50))
    desc = Column(Text)
    examples = Column(Text)
    strategic = Column(Text)
    params = Column(Text, nullable=False, default='{}')
    availability = Column(String(20), nullable=False, default='panel')
    backends = Column(Text, nullable=False, default='[]')
    sort_order = Column(Integer, nullable=False, default=0)
    use_yn = Column(String(1), nullable=False, default='Y')
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
