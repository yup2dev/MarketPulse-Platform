/**
 * TradeDialog — 거래 하나를 넣거나(매수 · 매도 · 배당) 고치고 지우는 창. PortfolioBar 가 연다.
 *
 *   <TradeDialog portfolio={cur} transactionId="" onClose={close} onSaved={changed} />
 *
 * transactionId 가 있으면 그 거래를 읽어 채운다 (읽기 = marketpulse/PortfolioTransactions, 쓰기 = /api/user-portfolio).
 * 가진 것보다 많이 팔게 되는 저장 · 삭제는 서버가 막는다 (oversell).
 */
import { useEffect, useState } from 'react';
import { Modal, confirmDialog, notify, portfolioAPI } from '../../../common';
import { BTN_DANGER, BTN_GHOST, BTN_PRIMARY, FIELD, Labeled, Seg, rowsOf, today } from './userShared';

const TX_TYPES = [{ id: 'BUY', label: '매수' }, { id: 'SELL', label: '매도' }, { id: 'DIVIDEND', label: '배당' }];
const EMPTY = { transaction_type: 'BUY', ticker_cd: '', quantity: '', price: '', commission: '', tax: '', notes: '' };
const text = (v) => (v ? String(v) : '');

const toForm = (t) => ({
  transaction_type: t.transaction_type, ticker_cd: t.symbol, quantity: String(t.quantity), price: String(t.price),
  commission: text(t.commission), tax: text(t.tax), notes: t.notes || '', transaction_date: t.transaction_date,
});

export default function TradeDialog({ portfolio, transactionId, onClose, onSaved }) {
  const id = portfolio.portfolio_id;
  const [tx, setTx] = useState(transactionId ? null : { ...EMPTY, transaction_date: today() });
  const [busy, setBusy] = useState(false);
  const set = (name) => (e) => setTx({ ...tx, [name]: e.target.value });

  useEffect(() => {
    if (!transactionId) return undefined;
    let alive = true;
    portfolioAPI.getTransactions(id)
      .then((r) => {
        if (!alive) return;
        const row = rowsOf(r).find((t) => t.transaction_id === transactionId);
        if (row) setTx(toForm(row));
        else onClose();
      })
      .catch((err) => {
        if (!alive) return;
        notify.fail(err, '거래를 불러오지 못했어요');
        onClose();
      });
    return () => { alive = false; };
  }, [id, transactionId, onClose]);

  const run = async (request, failed) => {
    setBusy(true);
    try {
      await request();
      onSaved();
    } catch (err) {
      notify.fail(err, failed);
      setBusy(false);
    }
  };

  const save = (e) => {
    e.preventDefault();
    const body = {
      ...tx, ticker_cd: tx.ticker_cd.trim(), quantity: Number(tx.quantity), price: Number(tx.price) || 0,
      commission: Number(tx.commission) || 0, tax: Number(tx.tax) || 0, notes: tx.notes.trim() || null,
    };
    run(() => (transactionId ? portfolioAPI.updateTransaction(id, transactionId, body) : portfolioAPI.addTransaction(id, body)),
      '거래를 저장하지 못했어요');
  };

  const remove = async () => {
    if (!(await confirmDialog({ message: `${tx.transaction_date} ${tx.ticker_cd} 거래를 지울까요?`, danger: true, okText: '지우기' }))) return;
    run(() => portfolioAPI.deleteTransaction(id, transactionId), '지우지 못했어요');
  };

  const dividend = tx?.transaction_type === 'DIVIDEND';
  const number = (name, label) => (
    <Labeled label={label}>
      <input className={`${FIELD} w-full text-right`} type="number" min="0" step="any" value={tx[name]} onChange={set(name)} />
    </Labeled>
  );

  return (
    <Modal open onClose={onClose} width="sm" title={`${transactionId ? '거래 고치기' : '거래 추가'} · ${portfolio.name}`}>
      {tx && (
        <form onSubmit={save} className="flex flex-col gap-3">
          <Labeled label="구분" group>
            <Seg label="거래 구분" size="sm" value={tx.transaction_type} onChange={(v) => setTx({ ...tx, transaction_type: v })} items={TX_TYPES} />
          </Labeled>
          <div className="grid grid-cols-2 gap-3">
            <Labeled label="종목 코드">
              <input autoFocus={!transactionId} className={`${FIELD} w-full`} placeholder="005930 · AAPL" maxLength={20} value={tx.ticker_cd} onChange={set('ticker_cd')} />
            </Labeled>
            <Labeled label="날짜">
              <input className={`${FIELD} w-full`} type="date" required max={today()} value={tx.transaction_date} onChange={set('transaction_date')} />
            </Labeled>
            {number('quantity', dividend ? '보유 수량' : '수량')}
            {number('price', dividend ? '주당 배당금' : '가격')}
            {number('commission', '수수료')}
            {number('tax', '세금')}
          </div>
          <Labeled label="메모">
            <input className={`${FIELD} w-full`} maxLength={500} value={tx.notes} onChange={set('notes')} />
          </Labeled>
          <div className="flex items-center gap-2 pt-1">
            {transactionId && <button type="button" className={BTN_DANGER} disabled={busy} onClick={remove}>지우기</button>}
            <span className="flex-1" />
            <button type="button" className={BTN_GHOST} onClick={onClose}>취소</button>
            <button type="submit" className={BTN_PRIMARY} disabled={busy || !tx.ticker_cd.trim() || !(Number(tx.quantity) > 0)}>저장</button>
          </div>
        </form>
      )}
    </Modal>
  );
}
