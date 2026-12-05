// 백엔드 = MarketPulsePlatform (FastAPI). 로컬 Fetcher(MarketPulseFetcher.exe)는 사용자 PC에서 돈다 — localFetcher.js.
//
// 주소:
//   개발(npm run dev)  VITE_API_URL 을 비우면 같은 주소의 /api 로 부른다 → vite.config.js 의 프록시가 localhost:8000 으로 넘긴다.
//                      같은 출처라 CORS · 쿠키 설정이 필요 없다.
//   배포(빌드)          VITE_API_URL=https://api.example.com 을 빌드 환경변수로 준다 (.env.production · Vercel 환경변수).
//                      백엔드에는 CORS_ORIGINS=<프론트 주소> · AUTH_COOKIE_SECURE=true (다른 사이트 도메인이면 AUTH_COOKIE_SAMESITE=none 도) 를 준다.
//   VITE_API_URL 없이 빌드하면 같은 출처의 /api 를 부른다 (프론트와 백엔드를 한 도메인 뒤에 둘 때).
//
// 의존성 없는 파일로 둔다 — client · endpoints · localFetcher 가 모두 여기서 읽어 순환 import 가 없다.
export const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');
export const API_BASE = `${API_BASE_URL}/api`;
