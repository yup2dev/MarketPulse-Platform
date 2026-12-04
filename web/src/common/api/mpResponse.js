/**
 * 응답은 MpResponse 다: { id, results, provider, warnings, chart, extra }.
 *   extra.results_metadata  일반 경로(저장소 · 메뉴 …)가 싣는 설명 값 (선택지 · 패널 상태 …)
 *   extra.metadata          모델(provider fetcher)이 싣는 표 전체 정보 (MetaResult — 기준일 · 패널 상태 …)
 *   extra.execution         실행 정보 (cached · duration_ms · row_count · executed_at)
 */

/** 응답의 설명 값 — extra.results_metadata 또는 extra.metadata, 없으면 빈 객체. */
export function resultsMeta(res) {
  return res?.extra?.results_metadata || res?.extra?.metadata || {};
}
