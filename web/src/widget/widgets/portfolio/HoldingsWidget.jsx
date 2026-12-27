/**
 * HoldingsWidget — 내 포트폴리오 (/api/user-portfolio). 보유는 거래에서 계산한다 (평균 단가법).
 *   머리   포트폴리오 고르기 · 새로 만들기 · 지우기
 *   요약   평가액 · 투자 원금 · 평가 손익 · 실현 손익 · 하루 변동 (기준 통화로 환산 — USDKRW 일별 환율)
 *   보유   종목별 수량 · 평균 단가 · 종가 · 평가액 · 손익 · 비중
 *   비중   섹터 · 통화 도넛          성과  기간별 평가액 · 원금 선, 또는 시간가중수익률 · 벤치마크 선 + 수익률 · 변동성 · 최대 낙폭
 *   거래   넣기(매수 · 매도 · 배당) · 지우기 — 가진 것보다 많이 팔면 서버가 막는다 (oversell)
 */
import { useCallback, useEffect, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import { confirmDialog, fmtCompact, fmtNumber, fmtPct, notify, portfolioAPI, toneOf } from '../../../common';
import WidgetCard from '../../../common/widget/WidgetCard';
import { MpChart, MpGrid } from '../../engine';
import {
  BTN_GHOST, BTN_PRIMARY, Empty, FIELD, IconBtn, Kpi, Labeled, PANEL, Seg, oneOf, rowsOf, today,
} from './userShared';

const PERIODS = ['1M', '3M', '6M', '1Y', 'YTD', 'ALL'];
const PERF_VIEWS = [{ id: 'value', label: '평가액' }, { id: 'return', label: '수익률' }];
const BENCH_NAMES = { '069500': 'KODEX 200', SPY: 'S&P 500' };
const TX_TYPES = [{ id: 'BUY', label: '매수' }, { id: 'SELL', label: '매도' }, { id: 'DIVIDEND', label: '배당' }];
const TX_LABEL = Object.fromEntries(TX_TYPES.map((t) => [t.id, t.label]));
const EMPTY_TX = { transaction_type: 'BUY', ticker_cd: '', quantity: '', price: '', commission: '', transaction_date: today() };

const money = (v, cur) => (v == null ? '—' : `${cur === 'USD' ? '$' : '₩'}${fmtCompact(v, 2)}`);

export default function HoldingsWidget({ onRemove }) {
  const [list, setList] = useState(null);
  const [cur, setCur] = useState(null);
  const [holdings, setHoldings] = useState([]);
  const [summary, setSummary] = useState(null);
  const [alloc, setAlloc] = useState(null);
  const [perf, setPerf] = useState([]);
  const [perfMeta, setPerfMeta] = useState(null);   // { benchmark, stats }
  const [perfView, setPerfView] = useState('value');
  const [period, setPeriod] = useState('3M');
  const [txs, setTxs] = useState([]);
  const [tx, setTx] = useState(EMPTY_TX);
  const [creating, setCreating] = useState(null);     // null · { name, currency }
  const [busy, setBusy] = useState(false);

  const loadList = useCallback(async () => {
    try {
      const rows = rowsOf(await portfolioAPI.getAll());
      setList(rows);
      setCur((c) => (rows.some((p) => p.portfolio_id === c) ? c
        : (rows.find((p) => p.is_default) || rows[0])?.portfolio_id || null));
    } catch (e) {
      notify.fail(e, '포트폴리오를 불러오지 못했어요');
      setList([]);
    }
  }, []);

  const loadDetail = useCallback(async (id) => {
    if (!id) { setHoldings([]); setSummary(null); setAlloc(null); setTxs([]); return; }
    try {
      const [h, a, t] = await Promise.all([portfolioAPI.getHoldings(id), portfolioAPI.getAllocation(id), portfolioAPI.getTransactions(id)]);
      setHoldings(rowsOf(h));
      setSummary(h?.extra?.summary || null);
      setAlloc(oneOf(a));
      setTxs(rowsOf(t));
    } catch (e) {
      notify.fail(e, '포트폴리오를 불러오지 못했어요');
    }
  }, []);

  const loadPerf = useCallback(async (id, p) => {
    if (!id) { setPerf([]); setPerfMeta(null); return; }
    try {
      const res = await portfolioAPI.getPerformance(id, p);
      setPerf(rowsOf(res));
      setPerfMeta(res?.extra || null);
    } catch {
      setPerf([]);
      setPerfMeta(null);
    }
  }, []);

  useEffect(() => { loadList(); }, [loadList]);
  useEffect(() => { loadDetail(cur); }, [cur, loadDetail]);
  useEffect(() => { loadPerf(cur, period); }, [cur, period, loadPerf]);

  const create = async (e) => {
    e.preventDefault();
    if (!creating?.name?.trim()) return;
    try {
      const row = rowsOf(await portfolioAPI.create({ name: creating.name.trim(), currency: creating.currency, is_default: !list?.length }))[0];
      setCreating(null);
      await loadList();
      if (row) setCur(row.portfolio_id);
    } catch (err) {
      notify.fail(err, '만들지 못했어요');
    }
  };

  const removePortfolio = async () => {
    const p = list?.find((x) => x.portfolio_id === cur);
    if (!p || !(await confirmDialog({ title: '포트폴리오 지우기', message: `'${p.name}' 와 거래 기록을 모두 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await portfolioAPI.delete(cur);
      setCur(null);
      loadList();
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  const addTx = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await portfolioAPI.addTransaction(cur, {
        ...tx, ticker_cd: tx.ticker_cd.trim(), quantity: Number(tx.quantity), price: Number(tx.price) || 0,
        commission: Number(tx.commission) || 0,
      });
      setTx({ ...EMPTY_TX, transaction_type: tx.transaction_type, transaction_date: tx.transaction_date });
      await Promise.all([loadDetail(cur), loadPerf(cur, period), loadList()]);
    } catch (err) {
      notify.fail(err, '거래를 넣지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  const removeTx = async (t) => {
    if (!(await confirmDialog({ message: `${t.transaction_date?.slice(0, 10)} ${t.ticker_cd} ${TX_LABEL[t.transaction_type] || ''} 거래를 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await portfolioAPI.deleteTransaction(cur, t.transaction_id);
      await Promise.all([loadDetail(cur), loadPerf(cur, period), loadList()]);
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  const ccy = summary?.currency || list?.find((p) => p.portfolio_id === cur)?.currency || 'KRW';
  const holdingCols = [
    { type: 'stock', header: '종목', symbol: 'symbol', name: 'name', width: 170 },
    { type: 'number', header: '수량', field: 'quantity', align: 'right' },
    { type: 'price', header: '평균 단가', field: 'avg_cost', currency: 'currency', align: 'right' },
    { type: 'price', header: '종가', field: 'current_price', currency: 'currency', align: 'right' },
    { type: 'change', header: '등락률', field: 'change_pct', align: 'right' },
    { header: `평가액(${ccy})`, field: (r) => ((r.market_value ?? r.total_cost) || 0) * (r.fx_rate ?? 0), align: 'right',
      render: (r) => money(r.fx_rate == null ? null : ((r.market_value ?? r.total_cost) || 0) * r.fx_rate, ccy) },
    { type: 'change', header: '손익률', field: 'unrealized_pnl_pct', align: 'right' },
    { type: 'pct', header: '비중', field: 'weight', align: 'right' },
  ];
  const txCols = [
    { type: 'date', header: '날짜', field: 'transaction_date', width: 100 },
    { header: '구분', field: 'transaction_type', width: 60, render: (r) => TX_LABEL[r.transaction_type] || r.transaction_type },
    { type: 'stock', header: '종목', symbol: 'ticker_cd', name: 'name', width: 160 },
    { type: 'number', header: '수량', field: 'quantity', align: 'right' },
    { type: 'number', header: '가격', field: 'price', align: 'right' },
    { type: 'number', header: '수수료', field: 'commission', align: 'right' },
    { id: 'del', header: '', width: 40, sortable: false,
      render: (r) => <IconBtn label="거래 지우기" onClick={() => removeTx(r)} danger><X size={12} /></IconBtn> },
  ];

  const pnlTone = summary?.unrealized_pnl;

  return (
    <WidgetCard title="포트폴리오" source="db" sourceNote="보유 = 거래 기록(평균 단가법) · 시세 = 마지막 일별 종가 · 환산 = USDKRW 일별 환율" onRemove={onRemove}>
      <div className="flex flex-col h-full min-h-0 gap-3 p-3 overflow-y-auto">
        <div className="flex flex-wrap items-center gap-2">
          {(list || []).length > 0 && (
            <Seg label="포트폴리오" value={cur} onChange={setCur}
              items={list.map((p) => ({ id: p.portfolio_id, label: p.name, sub: p.currency }))} />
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
          {cur && <span className="ml-auto"><IconBtn label="포트폴리오 지우기" onClick={removePortfolio} danger><Trash2 size={13} /></IconBtn></span>}
        </div>

        {list && !list.length && !creating && <Empty>포트폴리오를 만들고 매수 거래를 넣으면 보유 · 손익 · 성과를 계산해요</Empty>}

        {cur && (
          <>
            <div className="flex flex-wrap gap-2">
              <Kpi label="평가액" value={money(summary?.total_value, ccy)} sub={summary?.price_date ? `${summary.price_date} 종가` : null} />
              <Kpi label="투자 원금" value={money(summary?.total_cost, ccy)} />
              <Kpi label="평가 손익" value={money(summary?.unrealized_pnl, ccy)} sub={fmtPct(summary?.unrealized_pnl_pct)} tone={pnlTone} />
              <Kpi label="실현 손익" value={money(summary?.realized_pnl, ccy)} tone={summary?.realized_pnl} />
              <Kpi label="하루 변동" value={money(summary?.day_change, ccy)} sub={fmtPct(summary?.day_change_pct)} tone={summary?.day_change} />
            </div>
            {summary?.missing_fx?.length > 0 && (
              <p className="text-xs text-[#F5A623]">{summary.missing_fx.join(', ')} 환율이 없어 그 통화 종목은 합계에서 빠졌어요</p>
            )}

            <section className={PANEL}>
              <div className="px-3 py-2 text-[13px] font-bold border-b border-[var(--mp-tag)]">보유 종목 {holdings.length}</div>
              {holdings.length
                ? <MpGrid rows={holdings} options={{ columns: holdingCols, sortable: true, minWidth: 720, rowKey: 'symbol' }} />
                : <Empty>아래에서 매수 거래를 넣어 보세요</Empty>}
            </section>

            <div className="grid gap-3 md:grid-cols-2">
              <section className={`${PANEL} min-h-[260px]`}>
                <div className="px-3 py-2 text-[13px] font-bold border-b border-[var(--mp-tag)]">섹터 비중</div>
                <div className="flex-1 min-h-[220px] p-2">
                  {alloc?.by_sector?.length
                    ? <MpChart rows={alloc.by_sector} options={{ type: 'donut', value: 'weight', label: 'label', labelHeader: '섹터' }} />
                    : <Empty>보유 종목이 없어요</Empty>}
                </div>
              </section>
              <section className={`${PANEL} min-h-[260px]`}>
                <div className="flex items-center gap-2 px-3 py-1.5 border-b border-[var(--mp-tag)]">
                  <span className="text-[13px] font-bold flex-1">성과</span>
                  <Seg label="보기" size="sm" value={perfView} onChange={setPerfView} items={PERF_VIEWS} />
                  <Seg label="기간" size="sm" value={period} onChange={setPeriod} items={PERIODS.map((p) => ({ id: p, label: p }))} />
                </div>
                <PerfStats meta={perfMeta} />
                <div className="flex-1 min-h-[220px] p-2">
                  {perf.length > 1
                    ? <MpChart rows={perf} options={perfView === 'return'
                      ? { type: 'line', x: 'date', series: [{ field: 'twr_pct', label: '내 수익률 %' },
                        ...(perfMeta?.benchmark ? [{ field: 'bench_pct', label: `${BENCH_NAMES[perfMeta.benchmark] || perfMeta.benchmark} %` }] : [])] }
                      : { type: 'line', x: 'date', series: [{ field: 'value', label: '평가액' }, { field: 'cost', label: '원금' }] }} />
                    : <Empty>이 기간에 계산할 시세가 없어요</Empty>}
                </div>
              </section>
            </div>

            <section className={PANEL}>
              <div className="px-3 py-2 text-[13px] font-bold border-b border-[var(--mp-tag)]">거래 기록 {txs.length}</div>
              <form onSubmit={addTx} className="flex flex-wrap items-end gap-2 px-3 py-2.5 border-b border-[var(--mp-tag)]">
                <Labeled label="구분" group>
                  <Seg label="거래 구분" size="sm" value={tx.transaction_type} onChange={(v) => setTx({ ...tx, transaction_type: v })} items={TX_TYPES} />
                </Labeled>
                <Labeled label="종목"><input className={`${FIELD} !h-8 w-28`} placeholder="005930" value={tx.ticker_cd} maxLength={20}
                  onChange={(e) => setTx({ ...tx, ticker_cd: e.target.value })} /></Labeled>
                <Labeled label={tx.transaction_type === 'DIVIDEND' ? '보유 수량' : '수량'}>
                  <input className={`${FIELD} !h-8 w-24 text-right`} type="number" min="0" step="any" value={tx.quantity}
                    onChange={(e) => setTx({ ...tx, quantity: e.target.value })} /></Labeled>
                <Labeled label={tx.transaction_type === 'DIVIDEND' ? '주당 배당금' : '가격'}>
                  <input className={`${FIELD} !h-8 w-28 text-right`} type="number" min="0" step="any" value={tx.price}
                    onChange={(e) => setTx({ ...tx, price: e.target.value })} /></Labeled>
                <Labeled label="수수료"><input className={`${FIELD} !h-8 w-20 text-right`} type="number" min="0" step="any" value={tx.commission}
                  onChange={(e) => setTx({ ...tx, commission: e.target.value })} /></Labeled>
                <Labeled label="날짜"><input className={`${FIELD} !h-8`} type="date" max={today()} value={tx.transaction_date}
                  onChange={(e) => setTx({ ...tx, transaction_date: e.target.value })} /></Labeled>
                <button type="submit" className={`${BTN_PRIMARY} !h-8`} disabled={busy || !tx.ticker_cd.trim() || !(Number(tx.quantity) > 0)}>
                  <Plus size={13} />넣기
                </button>
              </form>
              {txs.length
                ? <MpGrid rows={txs} options={{ columns: txCols, sortable: true, minWidth: 560, rowKey: 'transaction_id' }} />
                : <Empty>거래가 없어요</Empty>}
            </section>
            <p className="text-[11px] text-[var(--mp-muted)]">
              가격은 종목 통화 기준이에요 · 합계 {fmtNumber(holdings.length)}종목 · 평가액은 {ccy} 로 환산
            </p>
          </>
        )}
      </div>
    </WidgetCard>
  );
}

/** 성과 한 줄 — 시간가중수익률 · 벤치마크 · 초과 · 변동성 · 최대 낙폭 (서버 extra.stats) */
function PerfStats({ meta }) {
  const st = meta?.stats;
  if (!st || st.return_pct == null) return null;
  const bench = meta.benchmark ? BENCH_NAMES[meta.benchmark] || meta.benchmark : null;
  const items = [
    ['수익률', fmtPct(st.return_pct), st.return_pct],
    bench && st.benchmark_pct != null && [bench, fmtPct(st.benchmark_pct), st.benchmark_pct],
    bench && st.excess_pct != null && ['초과', fmtPct(st.excess_pct), st.excess_pct],
    st.volatility_pct != null && ['변동성(연)', fmtPct(st.volatility_pct, 1, { sign: false }), null],
    ['최대 낙폭', fmtPct(st.max_drawdown_pct, 1), st.max_drawdown_pct || null],
  ].filter(Boolean);
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 px-3 py-1.5 text-[11px] border-b border-[var(--mp-tag)]"
      title="시간가중수익률 — 추가 매수 · 매도 금액을 빼고 가격 변화만 잰 수익률">
      {items.map(([label, value, tone]) => (
        <span key={label} className="tabular-nums">
          <span className="text-[var(--mp-muted)]">{label} </span>
          <b style={tone != null ? { color: toneOf(tone) } : undefined}>{value}</b>
        </span>
      ))}
    </div>
  );
}
