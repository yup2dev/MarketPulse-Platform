import { readFileSync } from 'node:fs';
import { describe, expect, it, vi } from 'vitest';

// 스펙 만들기 · 행 다듬기만 본다 — 차트 라이브러리는 끌어오지 않는다
const memory = {};
vi.stubGlobal('localStorage', { getItem: (k) => memory[k] ?? null, setItem: (k, v) => { memory[k] = v; }, removeItem: (k) => { delete memory[k]; } });
vi.mock('../widget/engine/Plot', () => ({ default: () => null, FONT: '', withAlpha: (c) => c }));

const { TRANSFORMS, TAB_FILTERS } = await import('../widget/registry/builtinWidgets');

// 운영 DB 와 같은 행 (tests/fixtures/reference)
const rowsOf = (name) => JSON.parse(readFileSync(new URL(`../../../tests/fixtures/reference/${name}.json`, import.meta.url), 'utf-8'));

describe('widget rows name functions that exist', () => {
  it('transforms and tab filters', () => {
    const used = [
      ...rowsOf('08_user_widgets').filter((w) => w.use_yn === 'Y').map((w) => w.transform),
      ...rowsOf('15_user_widget_options').filter((o) => /^tab\..+\.transform$/.test(o.opt_name)).map((o) => o.opt_value),
      ...rowsOf('01_common_codes').filter((c) => c.code_group === 'TRANSFORM').map((c) => c.code),
    ].filter(Boolean);
    expect(used.filter((name) => !TRANSFORMS[name])).toEqual([]);
    expect(rowsOf('13_user_widget_tabs').map((t) => t.filter).filter((f) => f && !TAB_FILTERS[f])).toEqual([]);
  });
});

describe('portfolio transforms', () => {
  const summary = {
    name: '내 계좌', currency: 'KRW', holdings: 2, price_date: '2026-12-24', total_value: 1_500_000, total_cost: 1_600_000,
    unrealized_pnl: -100_000, unrealized_pnl_pct: -6.25, realized_pnl: 0, day_change: 5_000, day_change_pct: 0.33, missing_fx: ['JPY'],
  };

  it('summary row becomes KPI cells in the portfolio currency', () => {
    const cells = Object.fromEntries(TRANSFORMS.portfolio_kpis.apply([summary]).map((c) => [c.id, c]));
    expect(cells.who).toMatchObject({ lead: true, label: '내 계좌', value: '2종목 · KRW · 2026-12-24 종가' });
    expect(cells.value.sub).toContain('JPY');
    expect(cells.pnl).toMatchObject({ value: '−₩100.00K', tone: -100_000, sub: '−6.25%' });
    expect(TRANSFORMS.portfolio_kpis.apply([])).toEqual([]);
  });

  it('performance runs oldest first and needs two points', () => {
    const response = { extra: { metadata: { benchmark_name: 'KODEX 200', stats: { volatility_pct: 18.24 } } } };
    const { rows, meta } = TRANSFORMS.portfolio_perf.apply([{ date: '2026-12-24' }, { date: '2026-12-23' }], { response });
    expect(rows.map((r) => r.date)).toEqual(['2026-12-23', '2026-12-24']);
    expect(meta).toEqual({ bench: '벤치마크 KODEX 200', vol: ' · 변동성(연) 18.2%' });
    expect(TRANSFORMS.portfolio_perf.apply([{ date: '2026-12-24' }], { response }).rows).toEqual([]);
  });
});

describe('theme series', () => {
  const metadata = { note: '자체 계산', refs: [{ y: 1e12, label: '1조 달러' }] };
  const row = (period, symbol, value, more) => ({ date: `${period}-01-01`, period, symbol, name: symbol, value, unit: 'USD', ...more });

  it('long rows become one row per period, estimates stacked last, dollars scaled', () => {
    const { rows, meta } = TRANSFORMS.theme_series.apply([
      row('2027', 'EST', 1.1e12, { estimate: true }), row('2026', 'AMZN', 4e11), row('2026', 'MSFT', 2e11), row('2026', 'EST', 2e11, { estimate: true }),
    ], { response: { extra: { metadata } } });
    expect(rows.map((r) => r.period)).toEqual(['2026', '2027']);
    expect(rows[0]).toMatchObject({ AMZN: 0.4, MSFT: 0.2, EST: 0.2 });
    expect(meta.series.map((s) => [s.field, s.estimate])).toEqual([['AMZN', false], ['MSFT', false], ['EST', true]]);
    expect(meta).toMatchObject({ unit: '조', refs: [{ y: 1, label: '1조 달러' }], note: '단위 달러 · 자체 계산' });
  });

  it('percent stays as is', () => {
    const { rows, meta } = TRANSFORMS.theme_series.apply([{ ...row('2026Q3', 'TOTAL', 116), unit: '%' }], { response: {} });
    expect([rows[0].TOTAL, meta.unit, meta.note]).toEqual([116, '%', '']);
  });
});
