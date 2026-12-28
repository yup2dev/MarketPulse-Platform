/**
 * 화면 — 이름 · 탭 목록은 DB 메뉴(store/menuStore)가 정하고, 여기는 코드로만 할 수 있는 것만 둔다.
 *
 *   SCREENS[화면 주소]
 *     needsSymbol · needsStrategy · needsQuantWorkflow · needsPortfolioBar · needsPortfolio   머리줄에 띄울 코드 부품
 *     tabs[탭 id]   코드 위젯이 있는 탭 — defaultWidgets(기본 배치) · widgets(위젯 메뉴 카탈로그)
 *                   여기 없는 탭은 위젯이 전부 DB 행이다 (기본 제공 위젯의 화면 등록)
 *
 * 화면 주소 · 탭 id 는 메뉴 행의 menu_path 다 ('/stock' · '/stock?tab=chart').
 */

export const SCREENS = {
  '/': { needsSymbol: true },
  '/stock': {
    needsSymbol: true,
    tabs: {
      // 한 위젯이 화면을 채운다
      chart: {
        defaultWidgets: [{ id: 'chart-studio-1', type: 'chart-studio', x: 0, y: 0, w: 12, h: 12 }],
        widgets: [{ id: 'chart-studio', name: 'Chart', description: 'Compare, indicators, macro overlay, events, split view, drawing' },
          { id: 'stock-notes', name: 'Notes', description: 'Your notes on the selected stock' }],
      },
    },
  },
  '/macro': {},
  '/industry': {},
  // 종목이 아니라 유니버스 단위 — 머리줄에 워크플로 줄. 머리줄의 전략(화면 변수 strategy)은 /backtest 와 같은 변수다
  '/quantlib': {
    needsQuantWorkflow: true,
    tabs: {
      strategy: {
        defaultWidgets: [{ id: 'quant-strategy-settings-1', type: 'quant-strategy-settings', x: 0, y: 0, w: 12, h: 14 }],
        widgets: [{ id: 'quant-strategy-settings', name: 'Strategy Settings', description: 'Build scoring rules from factor weights or an ML model' }],
      },
      portfolio: {
        defaultWidgets: [{ id: 'quant-portfolio-settings-1', type: 'quant-portfolio-settings', x: 0, y: 0, w: 12, h: 14 }],
        widgets: [{ id: 'quant-portfolio-settings', name: 'Portfolio Settings', description: 'Pick stocks within a universe, set weights and rebalancing' }],
      },
    },
  },
  // 머리줄 왼쪽에 전략 드롭다운 (widget/widgets/backtest/StrategyPicker)
  '/backtest': { needsStrategy: true },
  // 내 자산 — 보유 탭은 퀀트 화면처럼 머리줄(PortfolioBar)에서 포트폴리오를 고르고 나뉜 위젯이 같이 따른다
  '/portfolio': {
    needsPortfolioBar: true,
    tabs: {
      holdings: {
        defaultWidgets: [
          { id: 'portfolio-summary-1', type: 'portfolio-summary', x: 0, y: 0, w: 12, h: 2 },
          { id: 'portfolio-holdings-1', type: 'portfolio-holdings', x: 0, y: 2, w: 8, h: 7 },
          { id: 'portfolio-allocation-1', type: 'portfolio-allocation', x: 8, y: 2, w: 4, h: 7 },
          { id: 'portfolio-performance-1', type: 'portfolio-performance', x: 0, y: 9, w: 6, h: 8 },
          { id: 'portfolio-transactions-1', type: 'portfolio-transactions', x: 6, y: 9, w: 6, h: 8 },
        ],
        widgets: [
          { id: 'portfolio-summary', name: 'Portfolio Summary', description: 'Value, cost, unrealized and realized P&L, day change' },
          { id: 'portfolio-holdings', name: 'Holdings', description: 'Quantity, average cost, last close, P&L and weight per stock' },
          { id: 'portfolio-performance', name: 'Performance', description: 'Value vs cost, or time-weighted return vs benchmark, with risk stats' },
          { id: 'portfolio-allocation', name: 'Allocation', description: 'Sector and holding weights' },
          { id: 'portfolio-transactions', name: 'Transactions', description: 'Add buys, sells and dividends; holdings are computed from these' },
        ],
      },
      watchlist: {
        defaultWidgets: [{ id: 'my-watchlist-1', type: 'my-watchlist', x: 0, y: 0, w: 12, h: 12 },
          { id: 'my-notes-1', type: 'my-notes', x: 0, y: 12, w: 12, h: 10 }],
        widgets: [{ id: 'my-watchlist', name: 'Watchlist', description: 'Watchlist groups with last close and change' },
          { id: 'my-notes', name: 'Notes', description: 'Investment notes, optionally tied to a stock' }],
      },
      alerts: {
        defaultWidgets: [{ id: 'my-alerts-1', type: 'my-alerts', x: 0, y: 0, w: 12, h: 14 }],
        widgets: [{ id: 'my-alerts', name: 'Alerts', description: 'Price and daily-change alerts with history' }],
      },
    },
  },
  '/screener': {
    tabs: {
      screen: {
        defaultWidgets: [{ id: 'stock-screener-1', type: 'stock-screener', x: 0, y: 0, w: 12, h: 16 }],
        widgets: [{ id: 'stock-screener', name: 'Screener', description: 'Filter stocks by returns, trade value, sector and valuation' }],
      },
    },
  },
  '/admin': {},
};

const EMPTY_TAB = { defaultWidgets: [], widgets: [] };

/** 메뉴 주소 → [화면 주소, 탭 id] */
export function splitMenuPath(menuPath = '') {
  const [path, query] = menuPath.split('?');
  return [path || '/', new URLSearchParams(query).get('tab')];
}

/** 화면 주소의 1단계 메뉴 */
function screenMenu(menus, pathname) {
  return (menus || []).find((m) => splitMenuPath(m.menu_path)[0] === pathname);
}

/**
 * 화면 설정 — { label, categories: [{ id, label, defaultWidgets, widgets }], needs… }.
 * 메뉴에 없는 화면이면 null (없는 화면 · 권한 없는 화면).
 */
export function screenConfig(pathname, menus) {
  const menu = screenMenu(menus, pathname);
  if (!menu) return null;
  const code = SCREENS[pathname] || {};
  const categories = (menu.children || [])
    .map((c) => [splitMenuPath(c.menu_path)[1], c.menu_name])
    .filter(([id]) => id)
    .map(([id, label]) => ({ id, label, ...(code.tabs?.[id] || EMPTY_TAB) }));
  return { ...code, label: menu.menu_name, categories };
}

/** 화면 목록 — [{ path, label }] (메뉴 순서) */
export function screenList(menus) {
  return (menus || []).map((m) => ({ path: splitMenuPath(m.menu_path)[0], label: m.menu_name }));
}

/**
 * getGlobalWidgetCategories — 전 화면의 코드 위젯 카탈로그를 화면 단위 카테고리로 모은다.
 * WidgetMenu 가 현재 pane 카테고리 밖의 코드 위젯(chart-studio 등)도 내놓을 때 쓴다.
 * 같은 위젯 id 는 첫 등장만. needsPortfolio 화면은 includePortfolio 일 때만 (포트폴리오 문맥이 없으면 깨진다).
 */
export function getGlobalWidgetCategories({ menus, excludeIds, includePortfolio = false } = {}) {
  const seen = new Set(excludeIds ?? []);
  const result = [];
  for (const { path, label } of screenList(menus)) {
    const code = SCREENS[path] || {};
    if (!includePortfolio && code.needsPortfolio) continue;
    const widgets = [];
    for (const tab of Object.values(code.tabs || {})) {
      for (const w of tab.widgets || []) {
        if (seen.has(w.id)) continue;
        seen.add(w.id);
        widgets.push(w);
      }
    }
    if (widgets.length) result.push({ id: `page:${path}`, label, widgets });
  }
  return result;
}
