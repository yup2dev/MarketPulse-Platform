/**
 * themes — '테마 만들기'(설정 › 위젯)로 만든 위젯. 따로 저장하는 곳은 없다:
 * 고른 것이 전부 ThemeSeries 모델의 고정 파라미터라, 내 위젯(user_widgets) 행 하나로 저장된다.
 *
 *   편집 초안(draft)  ⇄  위젯 정의(params FIXED)      themeDraft · themeDefinition
 *   위젯 정의         →  DataWidget 스펙              themeSpec (기본 제공 테마 위젯과 같은 transform · 뷰)
 */
import { ALL_SCREENS } from './userWidgets';
import { toSpec } from './builtinWidgets';

export const THEME_MODEL = 'ThemeSeries';
const CUSTOM = 'custom';
/** 재무상태표 항목 묶음 — 시점 값이라 추정을 붙일 수 없다 (서버 선택지의 group) */
export const BALANCE_GROUP = '재무상태';
export const MAX_SYMBOLS = { sec: 10, fred: 6 };

const EMPTY_THEME = {
  widget_id: null, name: '', use_yn: 'Y', screens: [ALL_SCREENS],
  provider: 'sec', symbols: [], item: 'Revenue', measure: 'stack', base_symbols: [], base_item: '', period: 'quarter', projection: false,
  view: 'bar',
};

/** 새 테마의 시작점 — 출처마다 처음 계산 · 모양이 다르다 */
export const newTheme = (provider = 'sec') => ({ ...EMPTY_THEME, provider, ...(provider === 'fred' ? { measure: 'value', view: 'line' } : {}) });

const BIG_TECH = ['AMZN', 'MSFT', 'GOOGL', 'META', 'ORCL'];
/** 눌러서 시작하는 예시 */
export const THEME_EXAMPLES = [
  { name: '엔비디아 매출 ÷ 빅테크 5사 설비투자', symbols: ['NVDA'], item: 'Revenue', measure: 'ratio', base_symbols: BIG_TECH, base_item: 'Capital Expenditure', view: 'line' },
  { name: '미국 은행 4사 순이익', symbols: ['JPM', 'BAC', 'WFC', 'GS'], item: 'Net Income', measure: 'stack' },
  // 아마존은 연구개발비를 따로 신고하지 않는다
  { name: '빅테크 4사 연구개발비 전망', symbols: BIG_TECH.filter((s) => s !== 'AMZN'), item: 'Research & Development', measure: 'stack', period: 'annual', projection: true },
  { name: '미국 카드빚과 카드 연체율, 전년 대비', provider: 'fred', symbols: ['CCLACBW027SBOG', 'DRCCLACBS'], measure: 'yoy', view: 'line' },
].map((e) => ({ ...newTheme(e.provider), ...e }));

const list = (text) => String(text || '').split(',').map((s) => s.trim()).filter(Boolean);
const valuesOf = (def) => Object.fromEntries((def?.params || []).map((p) => [p.param_name, p.param_value]));

/** '테마 만들기'로 만든 위젯인가 */
export const isTheme = (def) => def?.model === THEME_MODEL && valuesOf(def).theme === CUSTOM;

/** 추정을 붙일 수 있는 조합인가 — 연간의 회사별 · 합계, 기간 동안 쌓이는 항목 (서버도 같은 규칙으로 막는다) */
export const canProject = (d, itemGroup) => d.provider === 'sec' && d.period === 'annual'
  && (d.measure === 'stack' || d.measure === 'total') && itemGroup !== BALANCE_GROUP;

/** 저장 · 미리보기 전에 빠진 것 — 없으면 null */
export function themeProblem(d) {
  if (!d.symbols.length) return d.provider === 'sec' ? '회사를 하나 이상 고르세요' : '통계를 하나 이상 고르세요';
  if (d.measure !== 'ratio') return null;
  if (d.provider === 'sec') return d.base_item ? null : '나눌 항목(B)을 고르세요';
  return d.symbols.length === 2 ? null : 'A ÷ B 는 통계를 정확히 두 개 고르세요';
}

/** 저장된 위젯 정의 → 편집 초안 */
export function themeDraft(def) {
  const v = valuesOf(def);
  const base = newTheme(def.provider);
  return {
    ...base,
    widget_id: def.widget_id, name: def.name, use_yn: def.use_yn, screens: def.screens?.length ? def.screens : base.screens,
    symbols: list(v.symbols), item: v.item || base.item, measure: v.measure || base.measure,
    base_symbols: list(v.base_symbols), base_item: v.base_item || '', period: v.period || base.period,
    projection: v.projection === 'true', view: def.view_type === 'line' ? 'line' : 'bar',
  };
}

/** 편집 초안 → 저장할 위젯 정의 (쓰지 않는 파라미터는 뺀다) */
export function themeDefinition(d) {
  const sec = d.provider === 'sec';
  const ratio = sec && d.measure === 'ratio';
  const params = {
    theme: CUSTOM,
    symbols: d.symbols.join(','),
    item: sec && d.item,
    measure: d.measure,
    base_item: ratio && d.base_item,
    base_symbols: ratio && d.base_symbols.join(','),
    period: d.period,
    projection: canProject(d) && d.projection && 'true',
  };
  return {
    name: d.name.trim(), description: '', group_name: '테마', provider: d.provider, model: THEME_MODEL,
    // 회사별 · 추정은 쌓아야 합계가 보이고, 통계 여러 개는 더할 수 있는 값이 아니라 나란히 놓는다
    view_type: d.view === 'line' ? 'line' : (sec ? 'stackedBar' : 'bar'),
    use_yn: d.use_yn, fields: [], screens: d.screens.length ? d.screens : [ALL_SCREENS],
    params: Object.entries(params).filter(([, v]) => v)
      .map(([param_name, param_value]) => ({ param_name, bind_type: 'FIXED', param_value, var_name: null })),
  };
}

/** 위젯 정의 → DataWidget 스펙 — 기본 제공 테마 위젯(theme-*)과 같은 행 모양으로 바꿔 같은 길로 그린다 */
export function themeSpec(def) {
  const query = def.params.map((p) => `${encodeURIComponent(p.param_name)}=${encodeURIComponent(p.param_value)}`).join('&');
  return toSpec({
    widget_id: def.widget_id, title: def.name || '새 테마', source: def.provider, view_type: def.view_type,
    endpoint: `/data/${def.provider}/${THEME_MODEL}?${query}`, transform: 'theme_series',
    options: { x: def.view_type === 'line' ? 'date' : 'period' },
  });
}
