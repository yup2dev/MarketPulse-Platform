/**
 * 위젯 공통 새로고침 — 모든 위젯 껍데기(WidgetCard · BaseWidget)의 ⟳ 버튼이 여기를 부른다.
 *
 *   <WidgetRefreshScope onRefresh={clearCaches}>위젯</WidgetRefreshScope>
 *
 * 누르면 onRefresh(캐시 비우기)를 부르고 위젯을 다시 mount 한다 → 위젯의 요청이 전부 새로 나간다.
 * 고른 값(종목 · 탭 · 컨트롤)은 widgetPersistence 에 있어 다시 mount 돼도 그대로다.
 * 위젯이 자기 onRefresh 를 주면 껍데기는 그것을 쓴다.
 */
import { Fragment, createContext, useCallback, useContext, useMemo, useState } from 'react';
import { RefreshCw } from 'lucide-react';

const WidgetRefreshContext = createContext(null);

export function WidgetRefreshScope({ onRefresh, children }) {
  const [round, setRound] = useState(0);
  const refresh = useCallback(() => {
    onRefresh?.();
    setRound((n) => n + 1);
  }, [onRefresh]);
  const value = useMemo(() => ({ refresh }), [refresh]);
  return (
    <WidgetRefreshContext.Provider value={value}>
      <Fragment key={round}>{children}</Fragment>
    </WidgetRefreshContext.Provider>
  );
}

/** 위젯을 다시 불러오는 함수 — 범위 밖(대시보드 그리드가 아닌 곳)이면 undefined */
export function useWidgetRefresh() {
  return useContext(WidgetRefreshContext)?.refresh;
}

/** 껍데기 머리줄의 ⟳ 버튼 */
export function RefreshButton({ onClick, spinning = false, className = '' }) {
  if (!onClick) return null;
  return (
    <button
      type="button"
      onMouseDown={(e) => e.stopPropagation()}
      onClick={(e) => { e.stopPropagation(); onClick(); }}
      disabled={spinning}
      aria-label="새로고침"
      title="새로고침"
      className={className}
    >
      <RefreshCw size={12} className={spinning ? 'animate-spin' : ''} />
    </button>
  );
}
