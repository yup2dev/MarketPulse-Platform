/**
 * 내 자산 화면(관심종목 · 포트폴리오 · 알림 · 스크리너)이 같이 쓰는 작은 부품.
 * 서버 응답은 MpResponse ({ results, extra }) 다 — results 가 객체 하나일 수도 있다.
 */
import { toneOf } from '../../../common';

export { BTN_DANGER, BTN_GHOST, BTN_PRIMARY, FIELD, LBL, ListItem, PANEL, Seg } from '../quant/quantShared';

/** results → 행 목록 */
export const rowsOf = (res) => {
  const r = res?.results;
  if (Array.isArray(r)) return r;
  return r ? [r] : [];
};

/** results → 객체 하나 */
export const oneOf = (res) => (Array.isArray(res?.results) ? res.results[0] : res?.results) || null;

/** 알림 · 관심종목이 바뀌었음을 머리줄(종 · 별)에 알린다 */
export const emitUserData = (kind) => window.dispatchEvent(new CustomEvent('mp:user-data', { detail: { kind } }));

/** 큰 숫자 한 칸 — 이름 · 값 · 아래 작은 줄 */
export function Kpi({ label, value, sub, tone }) {
  return (
    <div className="flex flex-col gap-0.5 min-w-[120px] px-3 py-2.5 rounded-md bg-[var(--mp-raised)] border border-[var(--mp-tag)]">
      <span className="text-[11px] text-[var(--mp-muted)]">{label}</span>
      <span className="text-[15px] font-bold tabular-nums" style={tone != null ? { color: toneOf(tone) } : undefined}>{value}</span>
      {sub != null && <span className="text-[11px] tabular-nums" style={tone != null ? { color: toneOf(tone) } : { color: 'var(--mp-muted)' }}>{sub}</span>}
    </div>
  );
}

/** 빈 상태 */
export function Empty({ children }) {
  return (
    <div className="m-3 px-3 py-6 border border-dashed border-[var(--mp-tile-line)] rounded-md text-center text-xs text-[var(--mp-muted)]">
      {children}
    </div>
  );
}

/** 칸 이름이 붙은 입력. group = 버튼 묶음(Seg) — <label> 로 감싸면 이름을 누를 때 첫 버튼이 눌린다 */
export function Labeled({ label, children, className = '', group = false }) {
  const Tag = group ? 'div' : 'label';
  return (
    <Tag className={`flex flex-col gap-1 ${className}`}>
      <span className="text-[11px] font-semibold text-[var(--mp-muted)]">{label}</span>
      {children}
    </Tag>
  );
}

/** 행 끝의 작은 아이콘 버튼 */
export function IconBtn({ label, onClick, children, danger = false }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick}
      className={`w-7 h-7 rounded flex items-center justify-center text-[var(--mp-muted)] hover:bg-[var(--mp-raised)] ${danger ? 'hover:text-[#FF8A94]' : 'hover:text-[var(--mp-text)]'}`}>
      {children}
    </button>
  );
}

/** 오늘 (이 브라우저의 날짜) YYYY-MM-DD */
export const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

/** 서버 시각(UTC, 시간대 표시 없음) → 이 브라우저의 'YYYY-MM-DD HH:MM' */
export function localTime(v) {
  if (!v) return '';
  const raw = String(v);
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(raw) ? raw : `${raw}Z`);
  if (Number.isNaN(d.getTime())) return raw;
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
