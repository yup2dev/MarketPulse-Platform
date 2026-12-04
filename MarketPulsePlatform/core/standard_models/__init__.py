"""표준 모델 — 어느 provider 가 선택돼도 공통으로 갖는 파라미터 · 칸의 약속. provider 는 이것을 상속해 소스별로 맞춘다.

경로는 표준 이름이 아니라 provider 의 등록 이름으로 생긴다 — /api/data/fred/FredSeries · /api/data/ecos/EcosSeries.
화면은 표준 칸만 믿으면 provider 를 바꿔도 깨지지 않는다.
가공용 Data 는 표준 Data 를 원본(__source__)으로 삼는다 — 그 표준을 주는 provider 마다 가공 경로가 생긴다.

규칙
  - 파일 하나 = 표준 모델 하나 (<모델>QueryParams 하나 + <모델>Data 하나). 도메인 폴더 없이 이 폴더에 평평하게 둔다
    — 파일 이름만으로 무엇인지 알 수 있게 짓는다.
  - **어느 provider 가 선택돼도 공통으로 갖는 칸만** 둔다. 한 provider 만 주는 칸은 그 provider 의 Data 에
    (stock_list 의 industry → db, stock_ranking 의 volume · trade_value → kis).
  - provider 를 전제한 기본값을 두지 않는다 (curr="USD" · country="KR" ✗) — 값은 provider 의 extract 가 채운다.
  - 파라미터도 같다 — 공통 파라미터만. 소스 고유 파라미터(KOSIS prd_se …)는 provider QueryParams 에.
  - 필드 이름으로 provider · request · ctx 는 쓰지 않는다 (경로 함수 인자와 겹친다).
  - 고정 선택지는 클래스의 __json_schema_extra__ = {"필드": {"choices": [...]}} — /schema · /docs 로 화면 드롭다운이 된다.
  - 의존: core.abstract 만 import 한다 (providers · core.query · app 을 모른다).

묶음 (폴더가 아니라 읽기용 목록)
  시계열 · 환율       series (fred · ecos · kosis) · fx_rate
  산업 지표           industry_indicator(공통 꼴) · mining_manufacturing_index · capacity_utilization · ict_exports · product_trade
  종목               price_history · stock_list · stock_ranking · stock_quote · stock_screener · company_profile ·
                     company_relations · news_events · research_reports · index_members · sector_summary
  채권 · 파생         bond_yield_benchmark · option_pricing
  기관 (13F)         institution_holdings · institution_summary · institution_list · institution_fund_performance
  퀀트               quant_snapshot
"""
