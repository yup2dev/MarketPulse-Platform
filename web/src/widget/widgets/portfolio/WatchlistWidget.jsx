/**
 * WatchlistWidget — 관심종목 묶음 (/api/watchlist).
 *   왼쪽  내 묶음 목록 · 새 묶음 · 이름 바꾸기 · 지우기
 *   오른쪽 종목 넣기(코드 · 티커) + 표 (마지막 종가 · 등락률 · 기준일) — 종목을 누르면 분석 화면
 * 머리줄 종목 고르기의 ☆ 는 기본 묶음('관심종목')에 넣고 뺀다 (quick-add) — 바뀌면 mp:user-data 로 서로 알린다.
 */
import { useCallback, useEffect, useState } from 'react';
import { Pencil, Plus, Trash2, X } from 'lucide-react';
import { confirmDialog, notify, watchlistAPI } from '../../../common';
import WidgetCard from '../../../common/widget/WidgetCard';
import { MpGrid } from '../../engine';
import { BTN_GHOST, BTN_PRIMARY, Empty, FIELD, IconBtn, ListItem, PANEL, emitUserData, rowsOf } from './userShared';

export default function WatchlistWidget({ onRemove }) {
  const [lists, setLists] = useState(null);
  const [cur, setCur] = useState(null);
  const [items, setItems] = useState([]);
  const [code, setCode] = useState('');
  const [naming, setNaming] = useState(null);      // null · { id?, name }
  const [busy, setBusy] = useState(false);

  const loadLists = useCallback(async () => {
    try {
      const rows = rowsOf(await watchlistAPI.getAll());
      setLists(rows);
      setCur((c) => (rows.some((w) => w.watchlist_id === c) ? c : rows[0]?.watchlist_id || null));
    } catch (e) {
      notify.fail(e, '관심종목을 불러오지 못했어요');
      setLists([]);
    }
  }, []);

  const loadItems = useCallback(async (id) => {
    if (!id) { setItems([]); return; }
    try {
      setItems(rowsOf(await watchlistAPI.getItems(id)));
    } catch (e) {
      notify.fail(e, '종목을 불러오지 못했어요');
    }
  }, []);

  useEffect(() => { loadLists(); }, [loadLists]);
  useEffect(() => { loadItems(cur); }, [cur, loadItems]);
  useEffect(() => {
    const on = (e) => { if (e.detail?.kind === 'watchlist') { loadLists(); loadItems(cur); } };
    window.addEventListener('mp:user-data', on);
    return () => window.removeEventListener('mp:user-data', on);
  }, [cur, loadLists, loadItems]);

  const add = async (e) => {
    e.preventDefault();
    const t = code.trim();
    if (!t) return;
    setBusy(true);
    try {
      if (cur) await watchlistAPI.addTicker(cur, { ticker_cd: t });
      else await watchlistAPI.quickAdd(t);          // 묶음이 없으면 기본 묶음 '관심종목'을 만들어 넣는다
      setCode('');
      await Promise.all([loadItems(cur), loadLists()]);
      emitUserData('watchlist');
    } catch (err) {
      notify.fail(err, '종목을 넣지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  const removeItem = async (t) => {
    try {
      await watchlistAPI.removeTicker(cur, t);
      setItems((xs) => xs.filter((x) => x.ticker_cd !== t));
      loadLists();
      emitUserData('watchlist');
    } catch (e) {
      notify.fail(e, '빼지 못했어요');
    }
  };

  const saveName = async (e) => {
    e.preventDefault();
    const name = naming?.name?.trim();
    if (!name) return;
    try {
      if (naming.id) {
        await watchlistAPI.update(naming.id, { name });
      } else {
        const row = rowsOf(await watchlistAPI.create({ name }))[0];
        if (row) setCur(row.watchlist_id);
      }
      setNaming(null);
      loadLists();
    } catch (err) {
      notify.fail(err, '저장하지 못했어요');
    }
  };

  const removeList = async () => {
    const wl = lists?.find((w) => w.watchlist_id === cur);
    if (!wl || !(await confirmDialog({ title: '묶음 지우기', message: `'${wl.name}' 묶음을 지울까요? 담긴 종목 ${wl.count}개도 같이 빠져요.`, danger: true, okText: '지우기' }))) return;
    try {
      await watchlistAPI.delete(cur);
      setCur(null);
      loadLists();
      emitUserData('watchlist');
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  const columns = [
    { type: 'stock', header: '종목', symbol: 'symbol', name: 'name', width: 170 },
    { type: 'price', header: '종가', field: 'price', currency: 'currency', align: 'right' },
    { type: 'change', header: '등락률', field: 'change_pct', align: 'right' },
    { type: 'muted', header: '기준일', field: 'date', width: 96 },
    { type: 'muted', header: '메모', field: 'notes', hide: true },
    {
      id: 'remove', header: '', width: 40, sortable: false,
      render: (r) => <IconBtn label={`${r.ticker_cd} 빼기`} onClick={() => removeItem(r.ticker_cd)} danger><X size={12} /></IconBtn>,
    },
  ];

  const curList = lists?.find((w) => w.watchlist_id === cur);

  return (
    <WidgetCard title="관심종목" source="db" sourceNote="종가 · 등락률 = 마지막으로 적재한 일별 시세" onRemove={onRemove}>
      <div className="flex h-full min-h-0 gap-3 p-3">
        <aside className={`${PANEL} w-[220px] flex-shrink-0`}>
          <div className="flex items-center gap-2 px-3 py-2.5 border-b border-[var(--mp-tag)]">
            <span className="text-[13px] font-bold flex-1">내 묶음</span>
            <IconBtn label="새 묶음" onClick={() => setNaming({ name: '' })}><Plus size={13} /></IconBtn>
          </div>
          {naming && (
            <form onSubmit={saveName} className="flex gap-1.5 p-2 border-b border-[var(--mp-tag)]">
              <input autoFocus className={`${FIELD} !h-8 flex-1 min-w-0`} placeholder="묶음 이름" value={naming.name}
                onChange={(e) => setNaming({ ...naming, name: e.target.value })} maxLength={100} />
              <button type="submit" className={`${BTN_PRIMARY} !h-8 !px-2.5`}>저장</button>
            </form>
          )}
          <div className="flex-1 overflow-y-auto p-1.5 flex flex-col gap-0.5">
            {(lists || []).map((w) => (
              <ListItem key={w.watchlist_id} on={w.watchlist_id === cur} onClick={() => setCur(w.watchlist_id)}
                title={w.name} sub={`${w.count}종목`} />
            ))}
            {lists && !lists.length && !naming && (
              <span className="px-2 py-3 text-xs text-[var(--mp-muted)]">아직 묶음이 없어요. 종목을 넣으면 '관심종목' 묶음이 생겨요.</span>
            )}
          </div>
        </aside>

        <section className={`${PANEL} flex-1 min-w-0`}>
          <div className="flex flex-wrap items-center gap-2 px-3 py-2.5 border-b border-[var(--mp-tag)]">
            <span className="text-[13px] font-bold">{curList?.name || '관심종목'}</span>
            {curList && (
              <>
                <IconBtn label="이름 바꾸기" onClick={() => setNaming({ id: cur, name: curList.name })}><Pencil size={12} /></IconBtn>
                <IconBtn label="묶음 지우기" onClick={removeList} danger><Trash2 size={12} /></IconBtn>
              </>
            )}
            <form onSubmit={add} className="ml-auto flex gap-1.5">
              <input className={`${FIELD} !h-8 w-40`} placeholder="005930 · AAPL" value={code} onChange={(e) => setCode(e.target.value)}
                aria-label="넣을 종목 코드" maxLength={20} />
              <button type="submit" className={`${BTN_GHOST} !h-8`} disabled={busy || !code.trim()}>
                <Plus size={13} />넣기
              </button>
            </form>
          </div>
          <div className="flex-1 min-h-0 overflow-auto">
            {cur ? (
              items.length ? (
                <MpGrid rows={items} options={{ columns, sortable: true, minWidth: 420, rowKey: 'ticker_cd' }} />
              ) : <Empty>종목 코드를 넣어 보세요 — 한국 종목은 6자리 코드, 미국 종목은 티커</Empty>
            ) : (
              <Empty>
                왼쪽 + 로 묶음을 만들거나, 종목 화면의 ☆ 를 눌러 담아 보세요
              </Empty>
            )}
          </div>
        </section>
      </div>
    </WidgetCard>
  );
}
