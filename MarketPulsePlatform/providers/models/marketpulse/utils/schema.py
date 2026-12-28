"""marketpulse 가 읽고 쓰는 테이블.

    MBS_IN_QUANT_PANEL        월별 패널 (월말 × 종목) — 배치(build_quant)가 적재. 백테스트 · 퀀트 화면의 재료
    MBS_IN_STK_PROFILE        종목 프로필 (이름 · 섹터 · 시가총액만) — 포트폴리오 구성 · 순위 표시
    MBS_IN_QUANT_SNAPSHOT     퀀트 산출물 (팩터 성과 · 모델 검증 · 국면 …) — 배치가 적재
    QuantFactorCatalog        퀀트 재료 목록 (팩터 · 모델 · 매크로 지표 · 벤치마크 · 유니버스) — DB 에 직접 적재한다
    MBS_BATCH_JOB · MBS_BATCH_RUN  배치 작업 목록 · 실행 기록 — 로컬 배치가 운영 DB 에 반영할 때 같이 올린다 (운영 모니터링)
    MBS_BATCH_TABLE               적재 테이블의 최신 기준일 · 행 수 — 반영(sync) 끝에 서버가 센다 (화면이 열 때마다 세지 않게)
    UserQuantStrategy(+Factor)    사용자 전략 (user_id NULL = 기본 제공)
    UserQuantPortfolio(+Item)     사용자 종목 묶음
    UserPortfolio(+Transaction)   내 포트폴리오 · 거래 기록 (읽기만 — 쓰기는 /api/user-portfolio)
    MBS_IN_STBD_MST · MBS_IN_STK_STBD · MBS_IN_FX_STBD   종목 마스터 · 일별 시세 · 일별 환율 (db provider 와 같은 테이블)

user_quant_* · portfolios · transactions · quant_factor_catalog 는 app/db/orm 에도 같은 테이블이 선언돼 있다 — provider 는 app 을 import 할 수 없어서(층 규칙) 따로 둔다.
여기서는 읽고 쓰는 칸만 선언한다 (users 외래키는 걸지 않는다 — 이 메타데이터에 users 가 없다).
운영은 데이터와 사용자 테이블이 한 파일이라 DbFetcher 의 세션 하나로 둘 다 읽는다.
"""
import uuid
from datetime import datetime

from sqlalchemy import DECIMAL, Boolean, Column, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class MBS_IN_QUANT_PANEL(Base):
    """퀀트 월별 패널 — t 월말 행의 점수는 t 월말까지의 가격만 쓰고, fwd_ret 은 t+1 월 수익률이다.
    벤치마크 지수는 stk_cd 가 '^' 로 시작하는 행 (점수 없음, close · fwd_ret 만)."""

    __tablename__ = 'mbs_in_quant_panel'

    id = Column(Integer, primary_key=True, autoincrement=True)
    universe = Column(String(30), nullable=False)
    base_ymd = Column(Date, nullable=False)
    stk_cd = Column(String(20), nullable=False)
    close = Column(Float)
    fwd_ret = Column(Float)
    mom_12_1 = Column(Float)
    mom_6_1 = Column(Float)
    rev_1m = Column(Float)
    lowvol = Column(Float)
    high52 = Column(Float)
    trend = Column(Float)
    p_gbt = Column(Float)
    p_mlp = Column(Float)
    p_logit = Column(Float)
    p_avg = Column(Float)
    p_stack = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('universe', 'base_ymd', 'stk_cd', name='uq_quant_panel'),
        Index('ix_quant_panel_universe_ymd', 'universe', 'base_ymd'),
    )


class MBS_IN_STK_PROFILE(Base):
    """종목 프로필 — 여기서 쓰는 칸만 (배치가 적재)."""

    __tablename__ = 'mbs_in_stk_profile'

    stk_cd = Column(String(20), primary_key=True)
    stk_nm = Column(String(200))
    sector = Column(String(100))
    market_cap = Column(DECIMAL(20, 2))


class UserQuantStrategy(Base):
    """전략 — 대상 종목 · 점수(factor | ml | none) · 매크로 조건 · 보유 수 · 리밸런싱."""

    __tablename__ = 'user_quant_strategies'

    strategy_id = Column(String(50), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(50), nullable=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(String(300))
    universe = Column(String(30), nullable=False)
    score_kind = Column(String(10), nullable=False, default='factor')
    model = Column(String(20))
    top_n = Column(Integer, nullable=False, default=30)
    rebalance = Column(String(1), nullable=False, default='M')
    basket_id = Column(String(50), ForeignKey('user_quant_portfolios.portfolio_id'), nullable=True)
    overlay = Column(Text)
    sort_seq = Column(Integer, nullable=False, default=0)
    use_yn = Column(String(1), nullable=False, default='Y')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    factors = relationship('UserQuantStrategyFactor', cascade='all, delete-orphan',
                           order_by='UserQuantStrategyFactor.factor_id', lazy='selectin')
    basket = relationship('UserQuantPortfolio', lazy='selectin', viewonly=True)


class UserQuantStrategyFactor(Base):
    __tablename__ = 'user_quant_strategy_factors'

    strategy_id = Column(String(50), ForeignKey('user_quant_strategies.strategy_id', ondelete='CASCADE'), primary_key=True)
    factor_id = Column(String(20), primary_key=True)
    weight = Column(Float, nullable=False, default=1.0)


class UserQuantPortfolio(Base):
    """종목 묶음 — weighting: equal | manual | mcap | invvol, rebalance: N | M | Q | Y."""

    __tablename__ = 'user_quant_portfolios'

    portfolio_id = Column(String(50), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(50), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    universe = Column(String(30), nullable=False)
    weighting = Column(String(10), nullable=False, default='equal')
    cash_pct = Column(Float, nullable=False, default=0.0)
    rebalance = Column(String(1), nullable=False, default='Q')
    cost_bps = Column(Float, nullable=False, default=10.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = relationship('UserQuantPortfolioItem', cascade='all, delete-orphan',
                         order_by='UserQuantPortfolioItem.seq', lazy='selectin')


class UserQuantPortfolioItem(Base):
    __tablename__ = 'user_quant_portfolio_items'

    portfolio_id = Column(String(50), ForeignKey('user_quant_portfolios.portfolio_id', ondelete='CASCADE'), primary_key=True)
    stk_cd = Column(String(20), primary_key=True)
    seq = Column(Integer, nullable=False, default=0)
    weight = Column(Float)


class UserPortfolio(Base):
    """내 포트폴리오 — 여기서 읽는 칸만."""

    __tablename__ = 'portfolios'

    portfolio_id = Column(String(50), primary_key=True)
    user_id = Column(String(50), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    currency = Column(String(10), default='USD')
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    transactions = relationship('UserTransaction', lazy='selectin')


class UserTransaction(Base):
    """거래 기록 — BUY · SELL · DIVIDEND."""

    __tablename__ = 'transactions'

    transaction_id = Column(String(50), primary_key=True)
    portfolio_id = Column(String(50), ForeignKey('portfolios.portfolio_id'), nullable=False, index=True)
    ticker_cd = Column(String(20), nullable=False)
    transaction_type = Column(String(20), nullable=False)
    quantity = Column(DECIMAL(20, 8), nullable=False)
    price = Column(DECIMAL(20, 4), nullable=False)
    commission = Column(DECIMAL(20, 4), default=0)
    tax = Column(DECIMAL(20, 4), default=0)
    total_amount = Column(DECIMAL(20, 4))
    transaction_date = Column(DateTime, nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class MBS_IN_STBD_MST(Base):
    """종목 마스터 — 여기서 쓰는 칸만."""

    __tablename__ = 'mbs_in_stbd_mst'

    ticker_cd = Column(String(20), primary_key=True)
    ticker_nm = Column(String(200), nullable=False)
    sector = Column(String(100))
    exchange = Column(String(50))
    curr = Column(String(10), default='USD')


class MBS_IN_STK_STBD(Base):
    """일별 시세 (종가 · 등락률) — 여기서 쓰는 칸만."""

    __tablename__ = 'mbs_in_stk_stbd'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stk_cd = Column(String(20), nullable=False)
    stk_nm = Column(String(100))
    sector = Column(String(100))
    curr = Column(String(10), default='USD')
    close_price = Column(DECIMAL(20, 4))
    change_rate = Column(DECIMAL(10, 4))
    base_ymd = Column(Date, nullable=False)


class MBS_IN_FX_STBD(Base):
    """일별 환율 — rate = 앞 통화 1단위당 뒤 통화 ('USDKRW')."""

    __tablename__ = 'mbs_in_fx_stbd'

    id = Column(Integer, primary_key=True, autoincrement=True)
    fx_cd = Column(String(20), nullable=False)
    rate = Column(DECIMAL(20, 6), nullable=False)
    base_ymd = Column(Date, nullable=False)


class MBS_IN_QUANT_SNAPSHOT(Base):
    """퀀트 산출물 스냅샷 — 배치(build_quant)가 학습 · 검증 결과를 적재. payload(행 목록) · meta 는 JSON 글.
    db provider 에도 같은 테이블이 있다 (provider 끼리는 import 하지 않는다)."""

    __tablename__ = 'mbs_in_quant_snapshot'

    id = Column(Integer, primary_key=True, autoincrement=True)
    universe = Column(String(30), nullable=False, index=True)
    dataset = Column(String(30), nullable=False)
    base_ymd = Column(Date, nullable=False)
    payload = Column(Text, nullable=False)
    meta = Column(Text)


class QuantFactorCatalog(Base):
    """퀀트 재료 — category: factor (패널 열) · model (패널 p_<key> 열) · macro (패널 '^' 행, sub = rate | price)
    · benchmark (패널 '^' 행 또는 equal) · universe (패널 universe). 여기서 읽는 칸만."""

    __tablename__ = 'quant_factor_catalog'

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(50), nullable=False)
    name = Column(String(100), nullable=False)
    name_ko = Column(String(100))
    category = Column(String(30), nullable=False)
    sub = Column(String(50))
    desc = Column(Text)
    sort_order = Column(Integer, nullable=False, default=0)
    use_yn = Column(String(1), nullable=False, default='Y')


class MBS_BATCH_JOB(Base):
    """배치 작업 하나 — 배치가 실행할 때마다 자기 작업 정의를 올린다.

    tables 는 그 작업이 적재하는 테이블 (쉼표) — 화면이 테이블마다 최신 기준일 · 행 수를 보여 준다.
    """

    __tablename__ = 'mbs_batch_job'

    job = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(String(300))
    tables = Column(String(500))
    schedule = Column(String(100))                  # 사람이 읽는 주기 ('매일' · '일요일')
    depends = Column(String(200))                   # 먼저 돌아야 하는 작업 (쉼표)
    sort_seq = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime)


class MBS_BATCH_RUN(Base):
    """배치 실행 한 번 — 운영 반영도 job='sync' 로 남는다.

    status: running · success · failed · skipped. detail 은 테이블별 적재 행 수 JSON ({"mbs_in_stk_stbd": 12034}).
    """

    __tablename__ = 'mbs_batch_run'

    run_id = Column(String(60), primary_key=True)  # <job>-<YYYYmmddHHMMSS>
    job = Column(String(50), nullable=False, index=True)
    status = Column(String(10), nullable=False)
    started_at = Column(DateTime, nullable=False, index=True)
    finished_at = Column(DateTime)
    duration_s = Column(Float)
    rows = Column(Integer)
    detail = Column(Text)
    message = Column(String(1000))
    host = Column(String(100))
    synced_at = Column(DateTime)                    # 운영 DB 에 반영된 시각


class MBS_BATCH_TABLE(Base):
    """적재 테이블 하나의 상태 — 반영(sync)이 그 테이블을 바꿀 때마다 서버가 다시 센다.

    COUNT(*) 는 큰 테이블(일봉 135만 행)에서 몇 초 걸린다 — 화면(BatchJobs)은 이 값을 읽기만 한다.
    """

    __tablename__ = 'mbs_batch_table'

    table_name = Column(String(64), primary_key=True)
    latest_ymd = Column(String(10))                 # base_ymd 의 최신값 (없는 테이블은 NULL)
    row_count = Column(Integer)
    updated_at = Column(DateTime)                   # 센 시각 (UTC)
