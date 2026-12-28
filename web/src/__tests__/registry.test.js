import { describe, expect, it, vi } from 'vitest';

// 위젯 컴포넌트는 브라우저 · 차트 라이브러리를 끌어온다 — 등록표 모양만 보므로 빈 컴포넌트로 바꾼다
vi.mock('../widget/widgets/chartstudio/ChartStudioWidget', () => ({ default: () => null }));
vi.mock('../widget/widgets/quant/StrategySettings', () => ({ default: () => null }));
vi.mock('../widget/widgets/quant/PortfolioSettings', () => ({ default: () => null }));
vi.mock('../widget/widgets/portfolio/PortfolioWidgets', () => Object.fromEntries(
  ['Summary', 'Holdings', 'Allocation', 'Performance', 'Transactions'].map((n) => [`Portfolio${n}Widget`, () => null]),
));
vi.mock('../widget/widgets/portfolio/WatchlistWidget', () => ({ default: () => null }));
vi.mock('../widget/widgets/portfolio/AlertsWidget', () => ({ default: () => null }));
vi.mock('../widget/widgets/portfolio/ScreenerWidget', () => ({ default: () => null }));
vi.mock('../widget/widgets/portfolio/NotesWidget', () => ({ default: () => null }));

const { WIDGET_ENDPOINTS } = await import('../widget/registry/widgetEndpoints');
const { SCREENS, getGlobalWidgetCategories, screenConfig, splitMenuPath } = await import('../widget/registry/urlWidgetMap');

const tabs = Object.entries(SCREENS).flatMap(([path, s]) => Object.entries(s.tabs || {}).map(([id, t]) => [`${path}?tab=${id}`, t]));

describe('code widget registry', () => {
  it('every default layout and catalog entry names a registered widget', () => {
    for (const [where, tab] of tabs) {
      for (const w of tab.defaultWidgets || []) expect(WIDGET_ENDPOINTS, `${where} default ${w.type}`).toHaveProperty([w.type]);
      for (const w of tab.widgets || []) expect(WIDGET_ENDPOINTS, `${where} catalog ${w.id}`).toHaveProperty([w.id]);
    }
  });

  it('default layouts have unique ids and sane grid positions', () => {
    for (const [where, tab] of tabs) {
      const ids = (tab.defaultWidgets || []).map((w) => w.id);
      expect(new Set(ids).size, where).toBe(ids.length);
      for (const w of tab.defaultWidgets || []) {
        expect(w.x + w.w, `${where} ${w.id}`).toBeLessThanOrEqual(12);
        expect(w.w > 0 && w.h > 0, `${where} ${w.id}`).toBe(true);
      }
    }
  });

  it('entries have a title, a component or endpoint, and known propsFrom keys', () => {
    for (const [id, e] of Object.entries(WIDGET_ENDPOINTS)) {
      expect(typeof e.title, id).toBe('string');
      expect(Boolean(e.component || e.endpoint), id).toBe(true);
      for (const p of e.propsFrom || []) expect(['symbol', 'portfolioId'], `${id} propsFrom`).toContain(p);
    }
  });
});

describe('screen config from DB menus', () => {
  const menus = [
    { menu_path: '/stock', menu_name: '종목', children: [{ menu_path: '/stock?tab=chart', menu_name: '차트' }, { menu_path: '/stock?tab=news', menu_name: '뉴스' }] },
    { menu_path: '/macro', menu_name: '매크로', children: [] },
  ];

  it('splits menu paths', () => {
    expect(splitMenuPath('/stock?tab=chart')).toEqual(['/stock', 'chart']);
    expect(splitMenuPath('')).toEqual(['/', null]);
  });

  it('merges code tabs into DB tabs and gives DB-only tabs empty code widgets', () => {
    const cfg = screenConfig('/stock', menus);
    expect(cfg.label).toBe('종목');
    expect(cfg.needsSymbol).toBe(true);
    const [chart, news] = cfg.categories;
    expect(chart.defaultWidgets.length).toBeGreaterThan(0);
    expect(news).toMatchObject({ id: 'news', defaultWidgets: [], widgets: [] });
    expect(screenConfig('/nope', menus)).toBeNull();
  });

  it('collects code widgets across screens once each', () => {
    const cats = getGlobalWidgetCategories({ menus, excludeIds: ['stock-notes'] });
    const ids = cats.flatMap((c) => c.widgets.map((w) => w.id));
    expect(ids).toContain('chart-studio');
    expect(ids).not.toContain('stock-notes');
  });
});
