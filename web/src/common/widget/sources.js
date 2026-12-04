/**
 * 데이터 출처 표기의 단일 기준. 모든 위젯 하단에 `Source: …` 로 붙는다.
 *
 * id 는 서버 응답(MpResponse)의 provider 값. 가능하면 응답의 provider 를 그대로 넘긴다 — 실제로 답한 소스다.
 * provider 이름은 DB(data_sources.name)가 기준이다 — /api/providers 를 받으면 setProviderNames 로 채운다
 * (common/api/endpoints providersAPI). 여기 둔 것은 provider 가 아닌 화면 쪽 출처뿐이다.
 */
const SCREEN_SOURCES = {
  user:     'Your data',
  backtest: 'Computed in browser',
};

let _names = {};

/** /api/providers 의 provider 목록 → 출처 이름 */
export function setProviderNames(providers) {
  _names = Object.fromEntries((providers || []).filter((p) => p?.id).map((p) => [String(p.id).toLowerCase(), p.name || p.id]));
}

/** id 또는 이미 사람이 읽는 라벨 → 표기. 모르는 id 는 그대로 보여 준다. */
export function sourceLabel(id) {
  if (id == null || id === '') return '';
  const key = String(id).toLowerCase();
  return _names[key] ?? SCREEN_SOURCES[key] ?? String(id);
}

/** string | string[] → 중복 없는 라벨 목록 */
export function sourceLabels(source) {
  const ids = Array.isArray(source) ? source : [source];
  return [...new Set(ids.map(sourceLabel).filter(Boolean))];
}

/**
 * 엔드포인트만 보고 알 수 있는 provider — 응답이 오기 전에도 출처를 띄우기 위해.
 * `/data/{provider}/…` 게이트웨이와 `?provider=` 쿼리를 읽는다.
 */
export function providerFromEndpoint(endpoint) {
  if (!endpoint) return null;
  const gw = /^\/data\/([a-z_]+)\//.exec(endpoint);
  if (gw && gw[1] !== '{provider}') return gw[1];
  const qp = /[?&]provider=([a-z_]+)/.exec(endpoint);
  return qp ? qp[1] : null;
}
