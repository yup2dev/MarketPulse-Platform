/**
 * PortfolioBar — 포트폴리오 화면 머리줄 (퀀트 화면의 QuantWorkflow 처럼):
 *   포트폴리오 고르기(화면 변수 portfolio) · 새로 만들기 · 지우기 — 아래 위젯(요약 · 보유 · 비중 · 성과 · 거래)이 같이 따른다
 *
 * 보유 탭(?tab=holdings, 탭이 없으면 첫 탭)에서만 그린다 — 관심종목 · 알림 탭은 포트폴리오와 상관없다.
 */
import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Plus, Trash2 } from 'lucide-react';
import { confirmDialog, notify, portfolioAPI } from '../../../common';
import { portfolioChanged, rowsOf, selectPortfolio, useCurrentPortfolio } from './portfolioData';
import { BTN_GHOST, BTN_PRIMARY, FIELD, IconBtn, Seg } from './userShared';

const HOLDINGS_TAB = 'holdings';

const CTL = 'flex items-center gap-1.5 h-8 px-2.5 rounded-md border border-[var(--mp-tile-line)] bg-[var(--mp-raised)] text-xs text-[var(--mp-muted)]';
const SELECT = 'bg-transparent text-[var(--mp-text)] font-bold outline-none cursor-pointer [&_option]:bg-[var(--mp-panel)]';

export default function PortfolioBar() {
  const [params] = useSearchParams();
  const tab = params.get('tab');
  const { list, cur } = useCurrentPortfolio();
  const [creating, setCreating] = useState(null);   // null · { name, currency }

  if (tab && tab !== HOLDINGS_TAB) return null;

  const create = async (e) => {
    e.preventDefault();
    if (!creating?.name?.trim()) return;
    try {
      const row = rowsOf(await portfolioAPI.create({ name: creating.name.trim(), currency: creating.currency, is_default: !list?.length }))[0];
      setCreating(null);
      if (row) selectPortfolio(row.portfolio_id);
      await portfolioChanged();
    } catch (err) {
      notify.fail(err, '만들지 못했어요');
    }
  };

  const remove = async () => {
    if (!cur || !(await confirmDialog({ title: '포트폴리오 지우기', message: `'${cur.name}' 와 거래 기록을 모두 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await portfolioAPI.delete(cur.portfolio_id);
      selectPortfolio('');
      await portfolioChanged();
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  return (
    <div className="flex-1 flex flex-wrap items-center gap-x-3 gap-y-2 min-w-0">
      {list?.length > 0 && (
        <label className={CTL}>
          포트폴리오
          <select aria-label="포트폴리오 선택" value={cur?.portfolio_id || ''} onChange={(e) => selectPortfolio(e.target.value)}
            className={`${SELECT} max-w-[220px]`}>
            {list.map((p) => <option key={p.portfolio_id} value={p.portfolio_id}>{p.name} · {p.currency}</option>)}
          </select>
        </label>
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
    </div>
  );
}
