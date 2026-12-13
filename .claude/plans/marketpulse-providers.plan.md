# MarketPulse provider 전부 옮기기 (2026-12-02 결정 — "21개 전부")

원본: `../index_analyzer/MarketpulsePlatform/providers/` (21개 provider · 모델 약 170개).
목표: 전부 이 프로젝트 구조로 — `providers/models/<p>/` (ECOS 꼴: `__init__.py` 등록 · 모델 파일은 클래스만 · `utils/helpers.py`),
표준은 `core/standard_models/<모델>.py`, fetcher_dict 키 = 표준 이름, command 는 `app/api/<도메인>.py` 에 모델당 하나.

## 참고 코드
- 2026-12-03 클린룸 규칙 폐지 — MarketPulse(index_analyzer) · OpenBB 코드를 참고 · 이식해도 된다. 일부 겹침은 괜찮다.

## 이름 규칙
- 같은 데이터는 표준 하나: MarketPulse 의 `EquityQuote` → 우리 `Quote`, `EquityInfo` → `Profile`, `EquityHistorical` → `PriceHistory`,
  `IndexConstituents` → `IndexMembers`, `FredSeries`/`EcosSeries`/`KosisSeries` → `Series`.
- 표준에는 그 이름으로 묶인 provider 모두가 주는 칸만 — provider 를 더할 때 표준이 너무 넓으면 좁힌다.
- WebSocketConnection (kis · polygon) 은 조회가 아니라 스트림 → TET 등록 안 함, Phase 4 `app/realtime` 에서.

## 진행 (✅ 끝 · ⏳ 진행 중 · ☐ 아직)
| 단계 | provider | 모델 (MarketPulse 키 → 우리 키) | 출처 | 상태 |
|---|---|---|---|---|
| 0 | db · ecos · kis · kosis · krx · quantlib | 이미 옮김 (kis WebSocket 제외) | MP | ✅ |
| 1 | nasdaqtrader | StockList | MP | ✅ |
| 1 | social | StockSentiment (글 1개 = 1행으로 바꿈) | MP | ✅ |
| 1 | nasdaq | EconomicCalendar · EarningsCalendar (← CalendarEarnings) | 문서 | ✅ |
| 1 | fred | Series · YieldCurve · 지표 11개(GdpReal · ConsumerPriceIndex · Unemployment · InterestRate · Employment · IndustrialProduction · ConsumerSentiment(← UniversityOfMichigan) · HousingStarts · RetailSales · NonFarmPayrolls · FedBalanceSheet) · 묶음 14개(KeyEconomicIndicators · EconomicRegime(History) · PhillipsCurve · InflationDecomposition · LaborMarketIndicators · JobsBreakdown · FinancialConditions · MarketSentiment(History) · RealRates · ActivityIndicators(← FredPmi, 실제는 CFNAI · Sahm) · YieldCurveHistory · InitialClaims). MP 의 잘못된 시리즈 ID 수정 (IPMAN · IPMINE · IPUTIL · RSFSXMV · RSGASS · RSFSDP · CE16OV …) | MP + FRED 문서 | ✅ |
| 2 | yahoo | PriceHistory · Quote(← EquityQuote · BatchQuotes — 쉼표로 여러 종목) · Profile(← EquityInfo) · KeyMetrics · HistoricalDividends · HistoricalSplits · EquityPeers · IncomeStatement · BalanceSheet · CashFlow · Financials(셋 묶음) · EquityHolders · CompanyCalendar · CompanyFilings · EquityEstimates · CompanyManagement · InsiderTrading · InsiderTradingSummary · InsiderHolders — 재무제표는 세로형(기간 · 계정 · 값) | yfinance 문서 | ✅ |
| 2 | polygon | CompanyNews · HistoricalEps · InsiderTrading(경로 /v1/reference/insider-transactions 는 MP 가 쓰던 것 — 공개 문서 미확인) · OptionsChains · EquityShortInterest · TechnicalIndicators · Orderbook(NBBO 근사). WebSocketConnection 은 Phase 4 | Polygon 문서 | ✅ |
| 2 | fmp | Quote · Profile · IncomeStatement · BalanceSheet · CashFlow · Financials · EquityEstimates(← AnalystEstimates) · AnalystRecommendations · AnalystRatings · RevenueSegments · EquitySearch · EquityActive · EquityGainers · EquityLosers · IndexMembers(← IndexConstituents) · YieldCurve(← BondPrices — FMP 에 개별 채권 가격 API 가 없어 국채 금리로) | FMP stable 문서 | ✅ |
| 2 | alphavantage | Quote · PriceHistory(← EquityTimeseries) · Profile(← EquityInfo) · FxRate(← ForexRates) · CurrencyHistorical · CryptoHistorical | Alpha Vantage 문서 | ✅ |
| 3 | wsj | EtfActive · EtfGainers · EtfLosers (← ETFActive · ETFGainers · ETFLosers) — 공개 JSON, 공식 문서 없음 · 칸 이름 미확인 | WSJ 공개 JSON | ✅ |
| 3 | tiingo | PriceHistory (← EquityHistorical) | Tiingo 문서 | ✅ |
| 3 | bls | Series (← BlsSeries) · SeriesSearch (← BlsSearch — BLS 에 계열 검색 API 가 없어 조사 목록 검색) | BLS 문서 | ✅ |
| 3 | eia | Series (계열 ID) · PetroleumStatusReport · ShortTermEnergyOutlook (분류표 → 계열 ID) | EIA v2 문서 | ✅ |
| 3 | oecd | ConsumerPriceIndex · Unemployment · CountryInterestRates · SharePriceIndex · CompositeLeadingIndicator · HousePriceIndex · GdpReal · GdpNominal · GdpForecast — 데이터흐름 · 키는 2026-12-02 SDMX 구조 질의 + 실제 API 로 확인 (9개 모두 실데이터 OK) | OECD SDMX API | ✅ |
| 4 | imf | AvailableIndicators · ConsumerPriceIndex · DirectionOfTrade · EconomicIndicators · MaritimeChokepointInfo · MaritimeChokepointVolume · PortInfo · PortVolume | IMF · PortWatch 문서 | ☐ |
| 4 | sec | CompanyFilings · CikMap · SymbolMap · EquitySearch · SicSearch · InstitutionsSearch · InstitutionsList · InstitutionalHoldings · Sec13fFilings · Form13FHR · InsiderTrading · EquityFtd · RssLitigation · SecFiling · HtmFile · SchemaFiles · NportDisclosure · CompareCompanyFacts · Financials · BalanceSheet(Growth) · CashFlow(Growth) · IncomeStatement(Growth) · LatestFinancialReports · ManagementDiscussionAnalysis | EDGAR 문서 | ⏳ 재무제표 4개(IncomeStatement · BalanceSheet · CashFlow · Financials — companyfacts XBRL, 2026-12-13) 끝. 나머지 ☐ |
| + | dart (OpenBB 에 없음 — 새로) | IncomeStatement · BalanceSheet · CashFlow · Financials (fnlttSinglAcntAll, 연결 · 별도) | OpenDART 문서 | ✅ 2026-12-13 — 실제 키로는 아직 확인 못 함 |

## 메모
- 가공 경로 provider 선택지 기본값은 이름 순 첫 provider — PriceHistory 는 alphavantage 가 먼저라 화면에서는 provider 를 꼭 준다.
- 표준 모델 · provider 모델은 생성기(scratchpad 의 gen_*.py)로 만들었다 — 결과 파일은 손으로 고쳐도 된다 (생성기를 다시 돌리지 않는다).

## 각 provider 를 옮길 때
1. 표준 모델: 있으면 재사용(필요하면 공통 칸으로 좁힘), 없으면 `core/standard_models/<모델>.py`
2. `providers/models/<p>/` — `mp-provider` skill 대로
3. command: `app/api/<도메인>.py` 에 `@router.command(model=…)` (이미 있으면 provider 만 붙는다)
4. 테스트: http 가짜로 정상 행 · 요청 · 오류
5. 이 표 갱신
