# MarketPulse Web

MarketPulsePlatform(`../MarketPulsePlatform`, FastAPI) 의 화면. React 18 + Vite + Tailwind + react-grid-layout.
`index_analyzer/MarketpulseWeb/app/frontend` 에서 가져와 이 플랫폼 API 에 맞췄다 — 따로 빌드 · 배포한다.

## 개발

```powershell
# 1) 백엔드 (프로젝트 루트에서)
$env:JWT_SECRET = "<길고 임의인 값>"
$env:FRED_API_KEY = "..."           # 운영자 키 — 필요한 provider 만
.venv\Scripts\python -m uvicorn MarketPulsePlatform.app.main:app --port 8000

# 2) 프론트 (web/ 에서)
npm ci
npm run dev                         # http://localhost:5173 — /api · /health 는 :8000 으로 프록시
```

`VITE_API_URL` 을 비우면 같은 출처의 `/api` 를 부른다 (개발은 vite 프록시, 배포는 같은 도메인 뒤의 리버스 프록시).

## 배포 (프론트와 백엔드를 다른 도메인에 둘 때)

| 어디 | 설정 |
|---|---|
| 프론트 빌드 | `VITE_API_URL=https://api.example.com npm run build` → `dist/` (Vercel 은 `vercel.json` 그대로) |
| 백엔드 | `CORS_ORIGINS=https://app.example.com` · `COOKIE_SAMESITE=none` · `COOKIE_SECURE=true` · `JWT_SECRET` |

로그인: 접근 토큰은 메모리에만, 새로 고침 토큰은 httpOnly 쿠키(경로 `/api/auth`). 새로 고침하면 `/api/auth/refresh` 로 복구한다.

## 플랫폼과 맞춘 곳

화면 코드는 예전 모양 그대로 두고 **`src/common/api/platform.js` 한 곳**에서 바꾼다.

| 무엇 | 바꾸는 법 |
|---|---|
| 데이터 요청 주소 | 옛 모델 이름 → 표준 이름 (`EquityHistorical` → `PriceHistory` …), `period=1y` → `start_date`, 모델이 받지 않는 파라미터(`ticker` 등) 제거 — 위젯 카탈로그를 보고 |
| 오류 | `{detail: {code, message}}` → `{detail: 문자열, code}` (`widget_incomplete` 는 걸린 자리를 이어 붙인다) |
| 사용자 | `is_admin` → `role: 'admin'` |
| 위젯 | 플랫폼 `/api/widgets` (소문자 코드 · `catalog_id`) ↔ 화면의 정의 (대문자 코드 · provider/model). 기본 위젯도 사용자 위젯과 같은 그리기(UniversalWidget)로 |
| 스키마 | `/api/widgets/catalog` 의 그 provider 항목 (파라미터 · 선택지 · 칸) |

위젯은 카탈로그의 command 경로를 부른다 (`/api/macro/series?provider=fred&…`). 헤더 기간 선택은 `start_date` · `end_date` 화면 변수를 채운다.

## 아직 없는 것 (화면에서 뺐다)

플랫폼에 백엔드가 아직 없어 메뉴 · 탭에서 뺀 것: QuantLib · Backtest · Admin(운영 모니터링) 화면, AI Copilot, 설정의 API 키 탭(키는 서버에 두지 않는다 — 운영자 환경 변수 · 로컬 Fetcher).
`src/common/api/endpoints.js` 의 `UNAVAILABLE` 표시 API(포트폴리오 · 관심 종목 · 알림 · 노트 · 스크리너 · 랭킹 · 내보내기 …)는 부르면 404 다.
로컬 Fetcher(exe, `127.0.0.1:8765`)와 실시간 시세 웹소켓(`/ws/quotes`)은 플랫폼 Phase 4 다 — 지금은 'Fetcher 꺼짐' 으로 보인다.
화면 배치 저장(`/api/workspace`)은 홈 대시보드에서 쓴다 (다른 화면은 브라우저에 저장 — 예전과 같다).
