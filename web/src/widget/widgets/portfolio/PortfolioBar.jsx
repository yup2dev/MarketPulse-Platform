/**
 * PortfolioBar — 포트폴리오 화면 머리줄 (퀀트 화면의 QuantWorkflow 처럼). 아래 위젯(요약 · 보유 · 비중 · 성과 · 거래)은
 * 전부 DB 정의(portfolio-*)이고, 화면 변수로 이 머리줄을 따른다:
 *
 *   portfolio      고른 포트폴리오 id — 비었거나 없는 id 면 기본 → 첫 포트폴리오로 맞춘다
 *   pf_rev         거래 · 포트폴리오를 바꾼 시각 — 위젯이 다시 부르게
 *   portfolio_tx   거래 표에서 누른 거래 id — 고치기 창(TradeDialog)을 연다
 *
 * 쓰기(포트폴리오 만들기 · 지우기, 거래 넣기 · 고치기 · 지우기)는 여기서 한다.
 * 보유 탭(?tab=holdings, 탭이 없으면 첫 탭)에서만 그린다 — 관심종목 · 알림 탭은 포트폴리오와 상관없다.
 */
import { useCallback, useEffect, useLayoutEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Plus, Trash2 } from 'lucide-react';
import { confirmDialog, notify, portfolioAPI } from '../../../common';
import { setShared, useShared } from '../../engine/shared';
import TradeDialog from './TradeDialog';
import { BTN_GHOST, BTN_PRIMARY, FIELD, IconBtn, Seg, rowsOf } from './userShared';

const HOLDINGS_TAB = 'holdings';

const CTL = 'flex items-center gap-1.5 h-8 px-2.5 rounded-md border border-[var(--mp-tile-line)] bg-[var(--mp-raised)] text-xs text-[var(--mp-muted)]';
const SELECT = 'bg-transparent text-[var(--mp-text)] font-bold outline-none cursor-pointer [&_option]:bg-[var(--mp-panel)]';

const bump = () => setShared('pf_rev', String(Date.now()));

export default function PortfolioBar() {
  const [params] = useSearchParams();
  const tab = params.get('tab');
  const shown = !tab || tab === HOLDINGS_TAB;
  const shared = useShared();
  const [list, setList] = useState(null);           // null = 아직 안 불러옴
  const [creating, setCreating] = useState(null);   // null · { name, currency }
  const [adding, setAdding] = useState(false);

  const load = useCallback(() => portfolioAPI.getAll()
    .then((r) => setList(rowsOf(r)))
    .catch((err) => notify.fail(err, '포트폴리오 목록을 불러오지 못했어요')), []);
  useEffect(() => { if (shown) load(); }, [shown, load]);

  const cur = list?.find((p) => p.portfolio_id === shared.portfolio) || list?.find((p) => p.is_default) || list?.[0] || null;
  const curId = cur?.portfolio_id || '';
  useEffect(() => {
    if (list) setShared('portfolio', curId);
  }, [list, curId]);

  // 고치던 거래는 화면을 떠나거나 새로 열면 잊는다 (화면 변수는 새로고침해도 남는다)
  useLayoutEffect(() => {
    setShared('portfolio_tx', '');
    return () => setShared('portfolio_tx', '');
  }, []);

  const closeTrade = useCallback(() => {
    setAdding(false);
    setShared('portfolio_tx', '');
  }, []);
  const savedTrade = () => {
    closeTrade();
    bump();
  };

  if (!shown) return null;

  const create = async (e) => {
    e.preventDefault();
    if (!creating?.name?.trim()) return;
    try {
      const row = rowsOf(await portfolioAPI.create({ name: creating.name.trim(), currency: creating.currency, is_default: !list?.length }))[0];
      setCreating(null);
      await load();
      if (row) setShared('portfolio', row.portfolio_id);
      bump();
    } catch (err) {
      notify.fail(err, '만들지 못했어요');
    }
  };

  const remove = async () => {
    if (!cur || !(await confirmDialog({ title: '포트폴리오 지우기', message: `'${cur.name}' 와 거래 기록을 모두 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await portfolioAPI.delete(cur.portfolio_id);
      setShared('portfolio', '');
      await load();
      bump();
    } catch (err) {
      notify.fail(err, '지우지 못했어요');
    }
  };

  const editing = shared.portfolio_tx || '';

  return (
    <div className="flex-1 flex flex-wrap items-center gap-x-3 gap-y-2 min-w-0">
      {list?.length > 0 && (
        <label className={CTL}>
          포트폴리오
          <select aria-label="포트폴리오 선택" value={curId} onChange={(e) => setShared('portfolio', e.target.value)}
            className={`${SELECT} max-w-[220px]`}>
            {list.map((p) => <option key={p.portfolio_id} value={p.portfolio_id}>{p.name} · {p.currency}</option>)}
          </select>
        </label>
      )}
      {cur && !creating && (
        <button type="button" className={`${BTN_PRIMARY} !h-8`} onClick={() => setAdding(true)}><Plus size={13} />거래 추가</button>
      )}
      {creating ? (
        <form onSubmit={create} className="flex items-center gap-1.5">
          <input autoFocus className={`${FIELD} !h-8 w-40`} placeholder="포트폴리오 이름" maxLength={100}
            value={creating.name} onChange={(e) => setCreating({ ...creating, name: e.target.value })} />
          <Seg label="기준 통화" size="sm" value={creating.currency} onChange={(c) => setCreating({ ...creating, currency: c })}
            items={[{ id: 'KRW', label: 'KRW' }, { id: 'USD', label: 'USD' }]} />
          <button type="submit" className={`${BTN_PRIMARY} !h-8`}>만들기</button>
          <button type="button" className={`${BTN_GHOST} !h-8`} onClick={() => setCreating(null)}>취소</button>
        </form>
      ) : (
        <button type="button" className={`${BTN_GHOST} !h-8`} onClick={() => setCreating({ name: '', currency: 'KRW' })}>
          <Plus size={13} />새 포트폴리오
        </button>
      )}
      {cur && !creating && <IconBtn label="포트폴리오 지우기" onClick={remove} danger><Trash2 size={13} /></IconBtn>}
      {cur && (adding || editing) && (
        <TradeDialog key={editing} portfolio={cur} transactionId={editing} onClose={closeTrade} onSaved={savedTrade} />
      )}
    </div>
  );
}
