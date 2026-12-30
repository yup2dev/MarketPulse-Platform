<p align="center">
  <a href="docs/assets/login.png"><img src="docs/assets/login.png" alt="MarketPulse 로그인 화면" width="100%"></a>
</p>

<h3 align="center">위젯 단위로 조립하는 금융 데이터 대시보드 — 플랫폼</h3>

<p align="center">
  <b>20개 데이터 소스와 130여 개 데이터 모델을 하나의 경로 규칙으로 묶었습니다.</b><br>
  provider 에 모델을 등록하면 API 가 저절로 생기고, 위젯은 그 API 를 DB 에 정의된 대로 그립니다.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-06b6d4" alt="version">
  <img src="https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="fastapi">
  <img src="https://img.shields.io/badge/React_18-20232A?logo=react&logoColor=61DAFB" alt="react">
</p>

<p align="center">
  📖 <a href="docs/DEVELOPMENT.md"><b>개발 문서</b></a> · <a href="docs/TET.md"><b>TET 파이프라인</b></a>
</p>

---

### 한눈에 보기

대시보드 → 종목 분석 → 거시경제 → 퀀트 → 백테스트. 모든 화면이 같은 위젯 시스템 위에 있습니다.

[![MarketPulse 화면 둘러보기](docs/assets/tour.gif)](docs/assets/tour.gif)

### 위젯은 고르기만 하면 됩니다

위젯 메뉴에서 검색해 체크하면 그 자리에 붙습니다. 배치는 사용자별로 서버에 저장됩니다.

[![위젯 추가](docs/assets/add-widget.gif)](docs/assets/add-widget.gif)

### 위젯 안에서 기간·소스를 바꿉니다

위젯마다 기간과 provider 를 따로 고르고, 바뀐 조회만 다시 나갑니다.

[![기간 전환](docs/assets/timeframe.gif)](docs/assets/timeframe.gif)

### 내 종목 · 내 포트폴리오 · AI Copilot

- **Screener** — 수익률 · 거래대금 · 섹터 조건 검색, 프리셋 · 조건 저장
- **Portfolio** — 거래 기록으로 계산하는 보유 · 손익 · 섹터 비중 · 성과, 관심종목(머리줄 ☆), 가격 알림(머리줄 종 배지)
- **AI Copilot (MCP)** — 내 Claude(Claude Code · Desktop)에 MarketPulse 를 MCP 서버로 연결하면, Claude 가 등록된 데이터 모델과 내 포트폴리오를 직접 조회해 답합니다. 서버에는 AI 키가 없습니다

---

## 화면

<table>
  <tr>
    <td width="50%"><a href="docs/assets/stock.png"><img src="docs/assets/stock.png" alt="종목 분석"></a></td>
    <td width="50%"><a href="docs/assets/macro.png"><img src="docs/assets/macro.png" alt="거시경제"></a></td>
  </tr>
  <tr>
    <td><b>종목 분석</b> — 캔들·이동평균 차트, 종목 정보</td>
    <td><b>거시경제</b> — 국채 수익률 곡선, 물가, 고용, 시장 심리</td>
  </tr>
  <tr>
    <td><a href="docs/assets/quant.png"><img src="docs/assets/quant.png" alt="퀀트"></a></td>
    <td><a href="docs/assets/backtest.png"><img src="docs/assets/backtest.png" alt="백테스트"></a></td>
  </tr>
  <tr>
    <td><b>퀀트</b> — 팩터 IC·롱숏 수익, ML 모델, 이번 달 전략 순위</td>
    <td><b>백테스트</b> — 누적 수익·낙폭, 월별 수익, 거래 내역, 롤링 샤프</td>
  </tr>
</table>

<details>
<summary><b>다크 모드</b></summary>
<br>
<img src="docs/assets/dashboard-dark.png" alt="대시보드 다크">
<table>
  <tr>
    <td width="50%"><img src="docs/assets/stock-dark.png" alt="종목 분석 다크"></td>
    <td width="50%"><img src="docs/assets/quant-dark.png" alt="퀀트 다크"></td>
  </tr>
</table>
</details>

---

## 아키텍처

```mermaid
flowchart TB
    subgraph Browser["브라우저 · Vercel"]
        W["위젯<br/>(React · DB 정의)"]
    end

    subgraph Server["서버 · Lightsail"]
        G["위젯 게이트<br/>(DB 위젯 행에 있는 데이터만)"]
        R["/api/data/{provider}/{등록 이름}<br/>등록된 모델마다 자동 생성"]
        Q["QueryExecutor<br/>캐시 · 단일 조회 락 · target 분기"]
        DB[("SQLite<br/>앱 표 · 기준 데이터 · 배치 적재 표")]
    end

    subgraph PC["사용자 PC"]
        F["Fetcher exe<br/>(내 PC)"]
    end

    B["배치<br/>(별도 저장소)"]
    EXT["외부 API<br/>FRED · ECOS · KOSIS · FMP · Polygon …"]
    YH["Yahoo Finance"]

    W -- "JWT" --> G --> R --> Q
    Q -- "target=server" --> EXT
    Q -. "target=local" .-> F
    F -.-> YH
    Q -- "target=db" --> DB
    B -- "적재" --> DB
```

> fetcher 가 어디서 돌지 스스로 밝힙니다 (`target = server | local | db`). `QueryExecutor` 는 그 값대로 서버에서 부르거나,
> 사용자 PC 로 넘기거나, DB 세션으로 읽을 뿐입니다. 어느 쪽이든 결과는 서버가 같은 `Data` 모델로 검증합니다.

### 이 구조가 주는 것

| | 무엇을 | 어떻게 |
|---|---|---|
| **1. 데이터 소스 추가 = 등록 한 줄** | 라우터를 고치지 않아도 API 와 `/docs` 에 바로 뜹니다 | `providers/models/<p>/` 폴더 + `fetcher_dict={"FredSeries": …}` → `/api/data/fred/FredSeries` 자동 생성. 가공 모델(`process_models`)도 원본을 주는 provider 마다 자동 |
| **2. 등록 이름이 곧 경로** | 표준 이름으로 여러 provider 를 묶은 가짜 경로가 없습니다 | `FredSeries` · `EcosSeries` · `KosisSeries` 는 각자의 경로. 같은 표준 모델을 상속하므로 칸은 같습니다 |
| **3. 막히는 조회는 사용자 PC 가** | 서버 IP 에서 막히는 Yahoo 는 사용자 PC 의 Fetcher 가 받아 옵니다 | `target="local"` fetcher 만 위임하고 결과는 서버가 다시 검증. Fetcher exe 는 [Releases](https://github.com/yup2dev/MarketPulse-Platform/releases/latest), 꺼져 있으면 `503 fetcher_offline` |
| **4. 사용자 키는 서버에 두지 않습니다** | 매매까지 되는 키(KIS 등)를 서버 DB 에 저장하지 않습니다 | 서버는 운영자 키(환경 변수)만 씁니다. 키가 없으면 `424 missing_key` → 위젯이 안내. 본인 계좌 키는 로컬 Fetcher 에 (DPAPI 암호화) |
| **5. 위젯에 등록된 데이터만** | API 는 자동으로 생기지만 아무 조회나 열려 있지 않습니다 | 기본 위젯 · 내 위젯 행의 endpoint 가 가리키는 (provider, 모델)만 — 아니면 `404 api_not_registered` (`WIDGET_GATE` · `WIDGET_GATE_LOCAL`) |
| **6. 선택지는 코드가 아니라 DB 행** | 메뉴 · 화면 · 탭, 위젯 코드표, provider 표시 정보, 퀀트 팩터 · 유니버스가 전부 DB 행입니다 | `menu_management` · `common_codes` · `data_sources` · `quant_factor_catalog` — 서버에 직접 적재하고 행을 고쳐 바꿉니다 |
| **7. 같은 조회는 한 번** | 같은 캐시 키로 몰린 요청은 원본을 한 번만 부릅니다 | Redis 캐시 + 키 단위 락. 결과를 사용자끼리 나눠도 되는 provider 만 캐시 (`CACHE_PROVIDERS`) |
| **8. 오류는 code 로** | 위젯이 메시지 문자열이 아니라 code 로 상태를 고릅니다 | `{detail: {code, message, provider?}}` — `missing_key` · `empty_data` · `fetcher_offline` · `upstream_error` · `rate_limited` … |
| **9. 경계는 테스트가 지킵니다** | `core ← providers ← app` 방향으로만 import 합니다 | `tests/test_architecture.py` · `tests/test_conventions.py` (provider 폴더 꼴 · TET 규칙) |

### 조회 한 건의 흐름

```mermaid
sequenceDiagram
    autonumber
    participant W as 위젯
    participant S as 서버 (QueryExecutor)
    participant C as 캐시
    participant F as 사용자 PC Fetcher
    participant X as 외부 API

    W->>S: GET /api/data/fred/FredSeries?symbol=DGS10 (Bearer)
    S->>S: 위젯 게이트 · 관리자 전용 모델 확인
    S->>C: 조회
    alt HIT
        C-->>W: 저장된 결과
    else MISS
        S->>S: 키 단위 락 (같은 조회는 한 번)
        alt target=local (Yahoo)
            S->>F: 사용자 PC 로 위임
            F->>X: 사용자 PC 에서 호출
            F-->>S: 행 (JSON)
        else target=server
            S->>X: 운영자 키로 호출
        end
        S->>S: Data 모델로 검증
        S->>C: 저장
        S-->>W: { results, provider, warnings, extra }
    end
```

### 하나의 경로 규칙, 130여 개 모델

위젯 메뉴의 **Data** 탭은 등록된 모델 전부입니다. provider 별로 묶여 있고, 파라미터 폼은 `/api/data/{provider}/{모델}/schema` 에서 자동으로 만들어집니다.
위젯을 직접 만들 때는 데이터 카탈로그가 파라미터 · 응답 칸으로 초안을 채웁니다.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/widget-catalog.png" alt="위젯 라이브러리"></td>
    <td width="50%"><img src="docs/assets/data-catalog.png" alt="데이터 모델 목록"></td>
  </tr>
  <tr>
    <td align="center">위젯 라이브러리 — 화면별로 묶인 기본 위젯</td>
    <td align="center">데이터 — provider 별 원천 모델</td>
  </tr>
</table>

<details>
<summary><b>연결된 데이터 소스</b></summary>
<br>

| 구분 | provider |
|---|---|
| 무키 공개 API | KRX · Nasdaq · nasdaqtrader · OECD · WSJ · SEC EDGAR · OFR · IMF PortWatch · 뉴욕 연준 · 미 재무부 · CFTC · Epoch AI |
| 닫아 둔 것 (`Provider.closed`, 약관 문제로 앱이 내보내지 않음) | FINRA · FinMind · Kalshi · DefiLlama |
| 키 기반 (운영자 키) | FRED · ECOS · KOSIS · DART · FMP · Polygon · Alpha Vantage · Tiingo · EIA · BLS · 한국투자증권(KIS 순위) · Social |
| 사용자 PC 실행 | Yahoo Finance · 한국투자증권 시세 · 차트 · 위험 지표(베타 …) · 내 계좌 잔고 · 주문 미리보기 (본인 키는 그 PC 에만 — 설정 › 증권 계좌. 운영 서버에는 KIS 키를 두지 않음. 주문 보내기는 꺼져 있음) |
| 적재 DB · 계산 | MarketPulse DB · MarketPulse(백테스트 · 퀀트 · 서버 상태) · QuantLib |

</details>

---

## 빠른 시작

```bash
# 1) 백엔드 — http://localhost:8000  (/docs 에 등록된 모델 경로가 전부 보입니다)
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"                             # 필요하면 ".[dev,krx,quant,backtest]"
cp .env.example .env                                # SECRET_KEY · 운영자 키
uvicorn MarketPulsePlatform.app.main:app --reload

# 2) 프론트엔드 — http://localhost:5173
cd web
npm install
echo 'VITE_API_URL=http://localhost:8000' > .env.local
npm run dev
```

빈 DB 에는 표만 만들어집니다. 메뉴 · 위젯 코드표 · provider 표시 정보 · 퀀트 카탈로그 · 기본 위젯은 DB 행이라,
화면을 보려면 기준 데이터를 DB 에 넣어야 합니다 (테스트가 쓰는 행: `tests/fixtures/reference/*.json`).

```bash
pytest   # 전체 테스트
```

---

## 프로젝트 구조

```
MarketPulse-Platform/
├── MarketPulsePlatform/
│   ├── core/              # 공통 기반 — common · abstract(QueryParams · Data · Fetcher) · standard_models · query(Registry · QueryExecutor)
│   ├── providers/         # models/<provider>/ (provider 하나 = 폴더 하나) · process_models/ (가공용 Data)
│   ├── app/               # FastAPI — 데이터 경로 자동 생성 · 로그인 · 메뉴 · 위젯 설정 · 저장소 · 관리자
│   └── worker/            # 사용자 PC Fetcher (MarketPulseFetcher.exe)
├── web/                   # React 프론트 (Vercel)
├── tests/                 # 아키텍처 · 규칙 · provider · API 테스트
└── docs/                  # 개발 문서 · TET 파이프라인
```

| 영역 | 사용 |
|---|---|
| Frontend | React 18 · Vite · Zustand · Plotly · Tailwind · react-grid-layout |
| Backend | FastAPI · SQLAlchemy 2 · Pydantic v2 · JWT(httpOnly refresh) |
| Data | SQLite · Redis · pandas · numpy · aiohttp · yfinance |
| Infra | AWS Lightsail · Vercel |

---

## 문서

- 📖 [개발 문서](docs/DEVELOPMENT.md) — 층 · 구조 · 조회 파이프라인 · 위젯 · 기준 데이터 · provider 추가 · 경로
- [TET 파이프라인](docs/TET.md) — transform_query · extract_data · transform_data, 표준 모델, 가공용 Data
- [위젯 엔진](web/src/widget/engine/README.md) — 위젯 스펙 · DB 정의 · 머리줄 공통 컨트롤

> **데이터 안내** — 화면의 수치는 각 provider 의 공개·유료 API 응답이며 투자 권유가 아닙니다.
