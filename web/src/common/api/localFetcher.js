/**
 * localFetcher — 사용자 PC 의 로컬 Fetcher(loopback :8765) 호출은 전부 여기서 한다.
 * 백엔드가 아니므로 apiClient 를 쓰지 않는다 (백엔드 토큰·쿠키가 실리면 안 된다).
 *
 *   pingFetcher()            실행 여부 (2초 타임아웃)
 *   shutdownFetcher()        종료 요청
 *   getFetcherLink()         웹 연동 스위치 상태 {linked, connected, logged_in, backend} — 모르면 null (구버전 Fetcher)
 *   setFetcherLink(linked)   웹 연동 켜기/끄기 — 끄면 Fetcher 는 서버 연결을 닫고 요청을 받지 않는다 (프로세스는 계속)
 *   syncFetcherToken(token)  로그인 JWT 전달 / clearFetcherToken(token) 제거
 *   FETCHER_WORKER_CONNECTED 워커가 클라우드 풀에 (재)합류했을 때 window 에 발행되는 이벤트
 *
 * ── 토큰 전달 ──
 * 로그인 JWT를 사용자 PC의 Fetcher에 전달한다.
 *
 * Fetcher는 이 토큰으로 클라우드 /ws/fetcher 워커풀에 합류한다(사용자별 워커).
 * 토큰은 토큰 파일로 저장되고, Fetcher는 파일 변경을 감지해 곧바로 (재)접속하므로
 * 갱신 시 Fetcher 재시작이 필요 없다.
 *
 * 전달 경로: loopback http://127.0.0.1:8765/user-token 으로 POST/DELETE
 *            (Fetcher가 안 떠 있으면 조용히 무시 — 워커 미참여)
 *
 * loopback(127.0.0.1)은 mixed-content 차단 예외라 https 페이지에서도 호출 가능하다.
 *
 * 토큰 파일은 이 PC의 모든 탭·환경(운영/로컬 개발)이 공유한다. 오래된 탭의 만료 토큰이나
 * 다른 백엔드의 토큰이 유효한 토큰을 덮어쓰면 워커가 403으로 풀에서 빠지므로,
 *   - 만료·형식 오류 토큰은 보내지 않고
 *   - 발급 백엔드(API_BASE_URL)를 함께 보내 Fetcher가 접속 대상과 대조하게 하며
 *   - 로그아웃 시엔 '내 토큰'일 때만 지우도록 토큰을 함께 보낸다.
 */
import { API_BASE_URL } from './base';

export const FETCHER_BASE = 'http://127.0.0.1:8765';

/** 워커가 풀에 (재)합류하면 window에 발행 — 합류 전에 실패한 조회의 재시도 신호. */
export const FETCHER_WORKER_CONNECTED = 'marketpulse:fetcher-worker-connected';

/**
 * 로컬 Fetcher 가 떠 있는가. loopback 은 mixed-content 차단 예외라 https 페이지에서도 된다.
 * Fetcher REST 는 CORS `*` 를 내려준다.
 */
export async function pingFetcher(timeoutMs = 2000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${FETCHER_BASE}/health`, { method: 'GET', signal: ctrl.signal, cache: 'no-store' });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(t);
  }
}

/**
 * 종료 요청 — 브라우저는 로컬 프로세스를 못 죽이므로 Fetcher 의 /shutdown 을 부른다.
 * 커스텀 헤더로 CORS preflight 를 강제 → 허용 origin 만 종료 가능(타 사이트의 임의 종료 차단).
 * 실패(이미 꺼짐 등)는 무시한다.
 */
export async function shutdownFetcher() {
  await fetch(`${FETCHER_BASE}/shutdown`, {
    method: 'POST',
    headers: { 'X-MarketPulse-Control': '1' },
  }).catch(() => {});
}

/**
 * 웹 연동 스위치 상태. 구버전 Fetcher(/link 없음)·꺼짐·네트워크 오류는 null — 부르는 쪽은 '켜짐'으로 본다.
 * GET /link 는 허용 origin 만 읽을 수 있다 (Fetcher CORS).
 */
export async function getFetcherLink(timeoutMs = 2000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${FETCHER_BASE}/link`, { method: 'GET', signal: ctrl.signal, cache: 'no-store' });
    if (!res.ok) return null;
    const body = await res.json();
    return typeof body?.linked === 'boolean' ? body : null;
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

/**
 * 웹 연동 켜기/끄기. JSON 본문이라 CORS preflight 를 거친다 → 허용 origin 만 바꿀 수 있다.
 * 성공하면 새 상태, 실패하면 Error (detail 을 담는다).
 */
export async function setFetcherLink(linked) {
  const res = await fetch(`${FETCHER_BASE}/link`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ linked: !!linked }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || `Fetcher ${res.status}`);
  return body;
}

/** 형식이 맞고 만료되지 않은 JWT인지 (서명은 검증하지 않음 — 명백한 폐기 토큰만 거른다). */
export function isUsableToken(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    return !!payload.sub && (!payload.exp || payload.exp * 1000 > Date.now());
  } catch {
    return false;
  }
}

/** fetcher 토큰을 Fetcher에 전달. 없거나 쓸 수 없는 토큰이면 기존 토큰을 건드리지 않는다. */
export async function syncFetcherToken(token) {
  if (!token || !isUsableToken(token)) return;
  try {
    // 로컬 Fetcher가 떠 있으면 토큰 전달, 없으면 fetch 실패 → 무시
    const res = await fetch(`${FETCHER_BASE}/user-token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token, backend: API_BASE_URL }),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      console.warn('[fetcher] 토큰 전달 거부:', body.detail || res.status);
    }
  } catch {
    /* Fetcher 미실행/네트워크 — 무시 (워커 미참여) */
  }
}

/** 로그아웃: 이 세션의 토큰(token)이 Fetcher에 저장된 토큰일 때만 제거한다. */
export async function clearFetcherToken(token) {
  try {
    // 토큰이 없는 세션은 Fetcher에 넣은 토큰도 없다 — 다른 세션의 토큰을 지우지 않게 생략
    if (!token) return;
    await fetch(`${FETCHER_BASE}/user-token`, {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    });
  } catch {
    /* Fetcher 미실행/네트워크 — 무시 */
  }
}

// ── 이 PC 의 데이터 소스 키 (KIS 계좌 키 …) ──
// 키는 로컬 Fetcher 에만 저장된다 (Windows DPAPI 암호화). 백엔드로는 보내지 않는다 — 여기 함수는 127.0.0.1 만 부른다.
// GET 은 가린 값만 돌려준다. PUT/DELETE 는 JSON 본문이라 preflight 를 거친다 → 허용 origin 만.

/** {keys: {kis: {appkey: 'PSab…' | null, …}}, fields: {kis: [...]}} — Fetcher 가 꺼져 있거나 구버전이면 null. */
export async function getFetcherKeys(timeoutMs = 2000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${FETCHER_BASE}/keys`, { method: 'GET', signal: ctrl.signal, cache: 'no-store' });
    if (!res.ok) return null;
    const body = await res.json();
    return body?.keys ? body : null;
  } catch {
    return null;
  } finally {
    clearTimeout(t);
  }
}

async function sendKeys(method, body) {
  const res = await fetch(`${FETCHER_BASE}/keys`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(out.detail || `Fetcher ${res.status}`);
  return out;
}

/** 키 저장 — values: {칸: 값}. 빈 문자열은 그 칸을 지운다. 입력하지 않은 칸은 보내지 않는다(그대로 둔다). */
export function saveFetcherKeys(provider, values) {
  return sendKeys('PUT', { provider, values });
}

/** 그 provider 의 키 전부 지우기. */
export function clearFetcherKeys(provider) {
  return sendKeys('DELETE', { provider });
}
