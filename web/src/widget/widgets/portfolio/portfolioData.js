/**
 * 내 포트폴리오 데이터 — 포트폴리오 화면의 머리줄(PortfolioBar)과 나뉜 위젯(요약 · 보유 · 비중 · 성과 · 거래)이 같이 쓴다.
 *
 *   고른 포트폴리오   화면 변수 portfolio (engine/shared — localStorage 에 남는다). 비었거나 없는 id 면 기본 → 첫 포트폴리오
 *   목록            usePortfolioStore.list — 처음 쓰는 곳이 한 번 불러온다
 *   위젯 데이터      usePortfolioResource(kind, id, arg) — 같은 (kind, id, arg) 요청은 위젯 여럿이 하나를 나눠 쓴다
 *   바뀜            거래 · 포트폴리오를 넣거나 지우면 portfolioChanged() → version 이 올라 모든 위젯이 다시 받는다
 */
import { useEffect, useState } from 'react';
import { create } from 'zustand';
import { portfolioAPI } from '../../../common';
import { setShared, useShared } from '../../engine/shared';

const rowsOf = (res) => {
  const r = res?.results;
  if (Array.isArray(r)) return r;
  return r ? [r] : [];
};

let listRequest = null;

export const usePortfolioStore = create((set) => ({
  list: null,       // null = 아직 안 불러옴
  error: null,
  version: 0,
  loadList: () => {
    listRequest ??= portfolioAPI.getAll()
      .then((res) => set({ list: rowsOf(res), error: null }))
      .catch((error) => set({ list: [], error }))
      .finally(() => { listRequest = null; });
    return listRequest;
  },
}));

const cache = new Map();   // 'kind|id|arg|version' → Promise

/** 거래 · 포트폴리오가 바뀌었다 — 목록과 모든 위젯 데이터를 다시 받는다 */
export function portfolioChanged() {
  cache.clear();
  usePortfolioStore.setState((s) => ({ version: s.version + 1 }));
  return usePortfolioStore.getState().loadList();
}

export const selectPortfolio = (id) => setShared('portfolio', id || '');

/** { list, cur, listError } — cur 는 고른 포트폴리오 행 (없으면 null). listError 면 '없음'이 아니라 못 불러온 것 */
export function useCurrentPortfolio() {
  const list = usePortfolioStore((s) => s.list);
  const listError = usePortfolioStore((s) => s.error);
  const loadList = usePortfolioStore((s) => s.loadList);
  const { portfolio } = useShared();
  useEffect(() => {
    if (list === null) loadList();
  }, [list, loadList]);
  const cur = list?.find((p) => p.portfolio_id === portfolio) || list?.find((p) => p.is_default) || list?.[0] || null;
  return { list, cur, listError };
}

const FETCH = {
  holdings: (id) => portfolioAPI.getHoldings(id),
  allocation: (id) => portfolioAPI.getAllocation(id),
  transactions: (id) => portfolioAPI.getTransactions(id),
  performance: (id, period) => portfolioAPI.getPerformance(id, period),
};

function fetchShared(key, run) {
  if (!cache.has(key)) {
    cache.set(key, run().catch((e) => {
      cache.delete(key);
      throw e;
    }));
  }
  return cache.get(key);
}

const NONE = { id: null, data: null, loading: false, error: null };

/**
 * { data, loading, error } — 다시 받는 동안에는 이전 data 를 그대로 둔다 (깜빡이지 않게).
 * 포트폴리오를 바꾸면 바로 비운다 — 새 이름 아래 앞 포트폴리오의 숫자가 보이면 안 된다.
 */
export function usePortfolioResource(kind, id, arg) {
  const version = usePortfolioStore((s) => s.version);
  const key = id ? `${kind}|${id}|${arg ?? ''}|${version}` : null;
  const [state, setState] = useState(NONE);
  useEffect(() => {
    if (!key) {
      setState(NONE);
      return undefined;
    }
    let alive = true;
    setState((s) => ({ id, data: s.id === id ? s.data : null, loading: true, error: null }));
    fetchShared(key, () => FETCH[kind](id, arg))
      .then((data) => { if (alive) setState({ id, data, loading: false, error: null }); })
      .catch((error) => { if (alive) setState({ id, data: null, loading: false, error }); });
    return () => { alive = false; };
  }, [key, kind, id, arg]);
  return state.id === (id || null) ? state : NONE;
}

export { rowsOf };
