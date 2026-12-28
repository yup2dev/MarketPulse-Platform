/**
 * 포트폴리오 위젯 — 한 덩어리였던 '포트폴리오' 위젯을 나눈 것. 퀀트 화면처럼 머리줄(PortfolioBar)에서 고른 포트폴리오를
 * 모든 위젯이 같이 따른다 (/api/user-portfolio — 보유는 거래 기록에서 평균 단가법으로 계산). 배치는 registry/urlWidgetMap.
 *
 *   portfolio-summary        평가액 · 투자 원금 · 평가 손익 · 실현 손익 · 하루 변동 (기준 통화로 환산 — USDKRW 일별 환율)
 *   portfolio-holdings       종목별 수량 · 평균 단가 · 종가 · 평가액 · 손익 · 비중
 *   portfolio-allocation     섹터 · 종목 비중 도넛
 *   portfolio-performance    기간별 평가액 · 원금 선, 또는 시간가중수익률 · 벤치마크 선 + 수익률 · 변동성 · 최대 낙폭
 *   portfolio-transactions   거래 넣기(매수 · 매도 · 배당) · 지우기 — 가진 것보다 많이 팔면 서버가 막는다 (oversell)
 *
 * 데이터는 portfolioData 가 나눠 준다 — 같은 요청은 한 번, 거래를 넣거나 지우면 모든 위젯이 다시 받는다.
 */
import { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { confirmDialog, errorMessage, fmtCompact, fmtNumber, fmtPct, notify, portfolioAPI, toneOf } from '../../../common';
import WidgetCard, { HeaderSeg } from '../../../common/widget/WidgetCard';
import { MpChart, MpGrid } from '../../engine';
import { portfolioChanged, rowsOf, useCurrentPortfolio, usePortfolioResource } from './portfolioData';
import { BTN_PRIMARY, Empty, FIELD, IconBtn, Kpi, Labeled, Seg, oneOf, today } from './userShared';

const SOURCE = 'db';
const PRICE_NOTE = '시세 = 마지막 일별 종가 · 환산 = USDKRW 일별 환율';
const PERIODS = ['1M', '3M', '6M', '1Y', 'YTD', 'ALL'];
const BENCH_NAMES = { '069500': 'KODEX 200', SPY: 'S&P 500' };
const TX_TYPES = [{ id: 'BUY', label: '매수' }, { id: 'SELL', label: '매도' }, { id: 'DIVIDEND', label: '배당' }];
const TX_LABEL = Object.fromEntries(TX_TYPES.map((t) => [t.id, t.label]));
const EMPTY_TX = { transaction_type: 'BUY', ticker_cd: '', quantity: '', price: '', commission: '', transaction_date: today() };

const money = (v, cur) => (v == null ? '—' : `${cur === 'USD' ? '$' : '₩'}${fmtCompact(v, 2)}`);
const refresh = () => { portfolioChanged(); };

/** 포트폴리오가 없거나 아직 목록을 받는 중이면 본문 대신 안내 — 있으면 children(cur) */
function WithPortfolio({ list, cur, children }) {
  if (list === null) return null;
  if (!cur) return <Empty>위의 &lsquo;새 포트폴리오&rsquo;로 시작하세요</Empty>;
  return children(cur);
}

const errorState = (error) => (error ? { kind: 'error', message: errorMessage(error, '포트폴리오를 불러오지 못했어요') } : undefined);

// ── 요약 ─────────────────────────────────────────────────────────────────────
export function PortfolioSummaryWidget({ onRemove }) {
  const { list, cur, listError } = useCurrentPortfolio();
  const { data, error } = usePortfolioResource('holdings', cur?.portfolio_id);
  const s = data?.extra?.summary;
  const ccy = s?.currency || cur?.currency || 'KRW';
  return (
    <WidgetCard title={cur ? `요약 · ${cur.name}` : '요약'} source={SOURCE} sourceNote={PRICE_NOTE} onRemove={onRemove} onRefresh={refresh}
      loading={list === null} state={errorState(listError || error)}
      actions={s?.missing_fx?.length > 0 && (
        <span className="text-xs text-[#F5A623]">{s.missing_fx.join(', ')} 환율이 없어 그 통화 종목은 합계에서 빠졌어요</span>
      )}>
      <div className="h-full overflow-auto px-3 pb-1">
        <WithPortfolio list={list} cur={cur}>{() => (
          <div className="grid gap-2 grid-cols-[repeat(auto-fit,minmax(120px,1fr))]">
            <Kpi label="평가액" value={money(s?.total_value, ccy)} sub={s?.price_date ? `${s.price_date} 종가` : null} />
            <Kpi label="투자 원금" value={money(s?.total_cost, ccy)} />
            <Kpi label="평가 손익" value={money(s?.unrealized_pnl, ccy)} sub={fmtPct(s?.unrealized_pnl_pct)} tone={s?.unrealized_pnl} />
            <Kpi label="실현 손익" value={money(s?.realized_pnl, ccy)} tone={s?.realized_pnl} />
            <Kpi label="하루 변동" value={money(s?.day_change, ccy)} sub={fmtPct(s?.day_change_pct)} tone={s?.day_change} />
          </div>
        )}</WithPortfolio>
      </div>
    </WidgetCard>
  );
}

// ── 보유 종목 ─────────────────────────────────────────────────────────────────
export function PortfolioHoldingsWidget({ onRemove }) {
  const { list, cur, listError } = useCurrentPortfolio();
  const { data, error } = usePortfolioResource('holdings', cur?.portfolio_id);
  const holdings = rowsOf(data);
  const ccy = data?.extra?.summary?.currency || cur?.currency || 'KRW';
  const cols = [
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
  return (
    <WidgetCard title={`보유 종목${holdings.length ? ` ${fmtNumber(holdings.length)}` : ''}`} source={SOURCE}
      sourceNote={`평균 단가법 · 가격은 종목 통화 · 평가액은 ${ccy}`} onRemove={onRemove} onRefresh={refresh}
      loading={list === null} state={errorState(listError || error)}>
      <WithPortfolio list={list} cur={cur}>{() => (holdings.length
        ? <MpGrid rows={holdings} options={{ columns: cols, sortable: true, minWidth: 720, rowKey: 'symbol' }} />
        : <Empty>거래 기록 위젯에서 매수 거래를 넣어 보세요</Empty>)}</WithPortfolio>
    </WidgetCard>
  );
}

// ── 비중 ─────────────────────────────────────────────────────────────────────
const ALLOC_TABS = [{ id: 'by_sector', label: '섹터 비중' }, { id: 'by_holding', label: '종목 비중' }];

export function PortfolioAllocationWidget({ onRemove }) {
  const { list, cur, listError } = useCurrentPortfolio();
  const { data, error } = usePortfolioResource('allocation', cur?.portfolio_id);
  const [tab, setTab] = useState('by_sector');
  const rows = oneOf(data)?.[tab] || [];
  return (
    <WidgetCard tabs={ALLOC_TABS} activeTab={tab} onTabChange={setTab} source={SOURCE} sourceNote="평가액 기준"
      onRemove={onRemove} onRefresh={refresh} loading={list === null} state={errorState(listError || error)}>
      <WithPortfolio list={list} cur={cur}>{() => (
        <div className="h-full min-h-0 p-2">
          {rows.length
            ? <MpChart rows={rows} options={{ type: 'donut', value: 'weight', label: 'label', labelHeader: tab === 'by_sector' ? '섹터' : '종목' }} />
            : <Empty>보유 종목이 없어요</Empty>}
        </div>
      )}</WithPortfolio>
    </WidgetCard>
  );
}

// ── 성과 ─────────────────────────────────────────────────────────────────────
const PERF_VIEWS = [{ value: 'value', label: '평가액' }, { value: 'return', label: '수익률' }];

export function PortfolioPerformanceWidget({ onRemove }) {
  const { list, cur, listError } = useCurrentPortfolio();
  const [period, setPeriod] = useState('3M');
  const [view, setView] = useState('value');
  const { data, error } = usePortfolioResource('performance', cur?.portfolio_id, period);
  const rows = rowsOf(data);
  const meta = data?.extra || null;
  const benchName = meta?.benchmark ? BENCH_NAMES[meta.benchmark] || meta.benchmark : null;
  const chart = view === 'return'
    ? { type: 'line', x: 'date', series: [{ field: 'twr_pct', label: '내 수익률 %' }, ...(benchName ? [{ field: 'bench_pct', label: `${benchName} %` }] : [])] }
    : { type: 'line', x: 'date', series: [{ field: 'value', label: '평가액' }, { field: 'cost', label: '원금' }] };
  return (
    <WidgetCard title="성과" source={SOURCE} sourceNote="시간가중수익률 · 벤치마크 = 같은 통화 ETF" onRemove={onRemove} onRefresh={refresh}
      loading={list === null} state={errorState(listError || error)}
      actions={<>
        <HeaderSeg ariaLabel="보기" value={view} onChange={setView} options={PERF_VIEWS} />
        <HeaderSeg ariaLabel="기간" value={period} onChange={setPeriod} options={PERIODS.map((p) => ({ value: p, label: p }))} />
      </>}>
      <WithPortfolio list={list} cur={cur}>{() => (
        <div className="flex flex-col h-full min-h-0">
          <PerfStats meta={meta} />
          <div className="flex-1 min-h-0 p-2">
            {rows.length > 1 ? <MpChart rows={rows} options={chart} /> : <Empty>이 기간에 계산할 시세가 없어요</Empty>}
          </div>
        </div>
      )}</WithPortfolio>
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
    <div className="flex flex-wrap gap-x-4 gap-y-1 px-3 pb-1.5 text-[11px]" title="시간가중수익률 — 추가 매수 · 매도 금액을 빼고 가격 변화만 잰 수익률">
      {items.map(([label, value, tone]) => (
        <span key={label} className="tabular-nums">
          <span className="text-[var(--mp-muted)]">{label} </span>
          <b style={tone != null ? { color: toneOf(tone) } : undefined}>{value}</b>
        </span>
      ))}
    </div>
  );
}

// ── 거래 기록 ─────────────────────────────────────────────────────────────────
export function PortfolioTransactionsWidget({ onRemove }) {
  const { list, cur, listError } = useCurrentPortfolio();
  const { data, error } = usePortfolioResource('transactions', cur?.portfolio_id);
  const txs = rowsOf(data);
  const [tx, setTx] = useState(EMPTY_TX);
  const [busy, setBusy] = useState(false);

  const add = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await portfolioAPI.addTransaction(cur.portfolio_id, {
        ...tx, ticker_cd: tx.ticker_cd.trim(), quantity: Number(tx.quantity), price: Number(tx.price) || 0,
        commission: Number(tx.commission) || 0,
      });
      setTx({ ...EMPTY_TX, transaction_type: tx.transaction_type, transaction_date: tx.transaction_date });
      await portfolioChanged();
    } catch (err) {
      notify.fail(err, '거래를 넣지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  const remove = async (t) => {
    if (!(await confirmDialog({ message: `${t.transaction_date?.slice(0, 10)} ${t.ticker_cd} ${TX_LABEL[t.transaction_type] || ''} 거래를 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await portfolioAPI.deleteTransaction(cur.portfolio_id, t.transaction_id);
      await portfolioChanged();
    } catch (err) {
      notify.fail(err, '지우지 못했어요');
    }
  };

  const cols = [
    { type: 'date', header: '날짜', field: 'transaction_date', width: 100 },
    { header: '구분', field: 'transaction_type', width: 60, render: (r) => TX_LABEL[r.transaction_type] || r.transaction_type },
    { type: 'stock', header: '종목', symbol: 'ticker_cd', name: 'name', width: 160 },
    { type: 'number', header: '수량', field: 'quantity', align: 'right' },
    { type: 'number', header: '가격', field: 'price', align: 'right' },
    { type: 'number', header: '수수료', field: 'commission', align: 'right' },
    { id: 'del', header: '', width: 40, sortable: false,
      render: (r) => <IconBtn label="거래 지우기" onClick={() => remove(r)} danger><X size={12} /></IconBtn> },
  ];

  return (
    <WidgetCard title={`거래 기록${txs.length ? ` ${fmtNumber(txs.length)}` : ''}`} source={SOURCE} sourceNote="보유 · 손익은 이 기록으로 계산"
      onRemove={onRemove} onRefresh={refresh} loading={list === null} state={errorState(listError || error)}>
      <WithPortfolio list={list} cur={cur}>{() => (
        <div className="flex flex-col h-full min-h-0">
          <form onSubmit={add} className="flex flex-wrap items-end gap-2 px-3 pb-2.5 border-b border-[var(--mp-tag)]">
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
          <div className="flex-1 min-h-0">
            {txs.length
              ? <MpGrid rows={txs} options={{ columns: cols, sortable: true, minWidth: 560, rowKey: 'transaction_id' }} />
              : <Empty>거래가 없어요</Empty>}
          </div>
        </div>
      )}</WithPortfolio>
    </WidgetCard>
  );
}
