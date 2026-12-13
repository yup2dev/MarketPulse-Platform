/**
 * ScreenerWidget — 종목 스크리너 (/api/screener → db EquityScreener).
 *   위     프리셋(DB 행 quant_factor_catalog category='screen') · 내 저장 조건
 *   왼쪽   시장 · 섹터 · 범위(최소 · 최대) · 정렬 — 수익률은 %, 거래대금은 억 원
 *   오른쪽 결과 표 — 종목을 누르면 분석 화면
 * 시세 · 수익률 · 거래대금은 전 종목이 있다. 시가총액 · PER · PBR · ROE 는 프로필이 있는 종목만 (sparse).
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Play, RotateCcw, Save, Trash2 } from 'lucide-react';
import { confirmDialog, notify, screenerAPI } from '../../../common';
import WidgetCard from '../../../common/widget/WidgetCard';
import { MpGrid } from '../../engine';
import { BTN_PRIMARY, Empty, FIELD, IconBtn, LBL, PANEL, Seg, rowsOf } from './userShared';

const EOK = 1e8;
const SCALE = { trade_value: EOK };                         // 화면 단위 → 서버 단위
const UNIT = { trade_value: '억 원' };
const MARKETS = [{ id: '', label: '전체' }, { id: 'domestic', label: '국내' }, { id: 'overseas', label: '해외' }];
const LIMITS = [50, 100, 200];
const SORT_LABEL = {
  trade_value: '거래대금', market_cap: '시가총액', change_1d: '1일 등락률', return_1w: '1주', return_1m: '1개월', return_3m: '3개월',
  return_6m: '6개월', return_1y: '1년', price: '종가', pe_ratio: 'PER', pb_ratio: 'PBR', roe: 'ROE', name: '이름',
};
const BASE = { sort_by: 'trade_value', ascending: false };

/** 화면 조건 → 서버 조건 (단위 바꾸기 · 빈 값 빼기) */
function toServer(f) {
  const out = {};
  for (const [k, v] of Object.entries(f)) {
    if (v === '' || v == null) continue;
    const base = k.replace(/_(min|max)$/, '');
    out[k] = base !== k && SCALE[base] ? Number(v) * SCALE[base] : v;
  }
  return out;
}

/** 서버 조건 → 화면 조건 */
function fromServer(f) {
  const out = { ...BASE };
  for (const [k, v] of Object.entries(f || {})) {
    if (k === 'limit') continue;
    const base = k.replace(/_(min|max)$/, '');
    out[k] = base !== k && SCALE[base] ? Number(v) / SCALE[base] : v;
  }
  return out;
}

const parse = (v) => {
  if (v && typeof v === 'object') return v;
  try { return JSON.parse(v || '{}'); } catch { return {}; }
};

export default function ScreenerWidget({ onRemove }) {
  const [fields, setFields] = useState([]);
  const [sorts, setSorts] = useState(Object.keys(SORT_LABEL));
  const [sectors, setSectors] = useState([]);
  const [presets, setPresets] = useState([]);
  const [saved, setSaved] = useState([]);
  const [filters, setFilters] = useState(BASE);
  const [limit, setLimit] = useState(100);
  const [more, setMore] = useState(false);
  const [result, setResult] = useState(null);           // { rows, count, price_date, title }
  const [busy, setBusy] = useState(false);
  const [naming, setNaming] = useState(null);          // 저장할 이름 (null = 닫힘)

  const loadSaved = useCallback(async () => {
    try { setSaved(rowsOf(await screenerAPI.getSaved())); } catch { setSaved([]); }
  }, []);

  useEffect(() => {
    screenerAPI.getFields().then((r) => { setFields(rowsOf(r)); if (r?.extra?.sorts) setSorts(r.extra.sorts); }).catch(() => {});
    screenerAPI.getSectors().then((r) => setSectors(rowsOf(r))).catch(() => {});
    screenerAPI.getPresets().then((r) => setPresets(rowsOf(r))).catch(() => {});
    loadSaved();
  }, [loadSaved]);

  const run = useCallback(async (f, title) => {
    setBusy(true);
    try {
      const res = await screenerAPI.screen(toServer(f), limit);
      setResult({ rows: rowsOf(res), count: res?.extra?.count, price_date: res?.extra?.price_date, title });
    } catch (e) {
      notify.fail(e, '검색하지 못했어요');
    } finally {
      setBusy(false);
    }
  }, [limit]);

  const applyPreset = (p) => {
    const f = fromServer(p.filters);
    setFilters(f);
    run(f, p.name);
  };

  const applySaved = (s) => {
    const f = fromServer(parse(s.filters));
    setFilters(f);
    run(f, s.name);
  };

  const save = async (e) => {
    e.preventDefault();
    const name = naming?.trim();
    if (!name) return;
    try {
      await screenerAPI.save({ name, filters: toServer(filters) });
      setNaming(null);
      notify.success('조건을 저장했어요');
      loadSaved();
    } catch (e) {
      notify.fail(e, '저장하지 못했어요');
    }
  };

  const removeSaved = async (s) => {
    if (!(await confirmDialog({ message: `'${s.name}' 조건을 지울까요?`, danger: true, okText: '지우기' }))) return;
    try {
      await screenerAPI.deleteSaved(s.screener_id);
      loadSaved();
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  const set = (k, v) => setFilters((f) => ({ ...f, [k]: v }));
  const shown = fields.filter((f) => more || !f.sparse);

  const columns = useMemo(() => [
    { type: 'rank', header: '#', width: 40 },
    { type: 'stock', header: '종목', symbol: 'symbol', name: 'name', width: 170 },
    { type: 'price', header: '종가', field: 'price', currency: 'currency', align: 'right' },
    { type: 'change', header: '1일', field: 'change_1d', align: 'right' },
    { type: 'change', header: '1주', field: 'return_1w', align: 'right', hide: true },
    { type: 'change', header: '1개월', field: 'return_1m', align: 'right' },
    { type: 'change', header: '3개월', field: 'return_3m', align: 'right' },
    { type: 'change', header: '6개월', field: 'return_6m', align: 'right', hide: true },
    { type: 'change', header: '1년', field: 'return_1y', align: 'right' },
    { type: 'compact', header: '거래대금(원)', field: 'trade_value', align: 'right' },
    { type: 'compact', header: '시가총액', field: 'market_cap', align: 'right', hide: true },
    { type: 'number', header: 'PER', field: 'pe_ratio', digits: 1, align: 'right', hide: true },
    { type: 'tag', header: '섹터', field: 'sector' },
    { type: 'muted', header: '거래소', field: 'exchange' },
  ], []);

  return (
    <WidgetCard title="스크리너" source="db" sourceNote="일별 시세 · 기간 수익률 · 거래대금(원 환산) · 프로필(시가총액 · PER 등은 일부 종목)" onRemove={onRemove}>
      <div className="flex flex-col h-full min-h-0 gap-3 p-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`${LBL} mr-1`}>프리셋</span>
          {presets.map((p) => (
            <button key={p.id} type="button" title={p.description || undefined} onClick={() => applyPreset(p)}
              className="h-7 px-2.5 rounded-full border border-[var(--mp-tile-line)] text-xs hover:bg-[var(--mp-raised)]">
              {p.name}
            </button>
          ))}
          {!presets.length && <span className="text-xs text-[var(--mp-muted)]">없음</span>}
          {saved.length > 0 && <span className={`${LBL} ml-3 mr-1`}>내 조건</span>}
          {saved.map((s) => (
            <span key={s.screener_id} className="flex items-center h-7 pl-2.5 pr-0.5 rounded-full bg-[var(--mp-raised)] border border-[var(--mp-tag)] text-xs">
              <button type="button" onClick={() => applySaved(s)} className="hover:text-[var(--mp-accent)]">{s.name}</button>
              <IconBtn label={`${s.name} 지우기`} onClick={() => removeSaved(s)} danger><Trash2 size={11} /></IconBtn>
            </span>
          ))}
        </div>

        <div className="flex flex-1 min-h-0 gap-3">
          <aside className={`${PANEL} w-[280px] flex-shrink-0 overflow-y-auto`}>
            <div className="flex flex-col gap-3 p-3">
              <div className="flex flex-col gap-1">
                <span className={LBL}>시장</span>
                <Seg label="시장" size="sm" value={filters.market || ''} onChange={(v) => set('market', v)} items={MARKETS} />
              </div>
              <label className="flex flex-col gap-1">
                <span className={LBL}>섹터</span>
                <select className={FIELD} value={filters.sector || ''} onChange={(e) => set('sector', e.target.value)}>
                  <option value="">전체</option>
                  {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
              <div className="flex flex-col gap-1.5">
                <span className={LBL}>범위 (최소 ~ 최대)</span>
                {shown.map((f) => (
                  <div key={f.field} className="flex items-center gap-1.5">
                    <span className="w-[84px] text-xs truncate" title={f.label}>{f.label}</span>
                    <input className={`${FIELD} !h-7 w-0 flex-1 !px-1.5 text-right`} type="number" step="any" aria-label={`${f.label} 최소`}
                      value={filters[`${f.field}_min`] ?? ''} onChange={(e) => set(`${f.field}_min`, e.target.value)} />
                    <span className="text-[var(--mp-muted)] text-xs">~</span>
                    <input className={`${FIELD} !h-7 w-0 flex-1 !px-1.5 text-right`} type="number" step="any" aria-label={`${f.label} 최대`}
                      value={filters[`${f.field}_max`] ?? ''} onChange={(e) => set(`${f.field}_max`, e.target.value)} />
                    <span className="w-9 text-[10.5px] text-[var(--mp-muted)]">{UNIT[f.field] || (f.unit === '%' ? '%' : '')}</span>
                  </div>
                ))}
                {fields.some((f) => f.sparse) && (
                  <button type="button" className="self-start text-[11.5px] text-[var(--mp-accent)]" onClick={() => setMore((m) => !m)}>
                    {more ? '간단히' : '시가총액 · PER · PBR · ROE (일부 종목만)'}
                  </button>
                )}
              </div>
              <div className="flex flex-col gap-1">
                <span className={LBL}>정렬</span>
                <div className="flex gap-1.5">
                  <select className={`${FIELD} flex-1`} value={filters.sort_by || 'trade_value'} onChange={(e) => set('sort_by', e.target.value)}>
                    {sorts.map((s) => <option key={s} value={s}>{SORT_LABEL[s] || s}</option>)}
                  </select>
                  <Seg label="정렬 방향" size="sm" value={filters.ascending ? 'asc' : 'desc'} onChange={(v) => set('ascending', v === 'asc')}
                    items={[{ id: 'desc', label: '큰 순' }, { id: 'asc', label: '작은 순' }]} />
                </div>
              </div>
              <div className="flex flex-col gap-1">
                <span className={LBL}>최대 종목 수</span>
                <Seg label="최대 종목 수" size="sm" value={limit} onChange={setLimit} items={LIMITS.map((n) => ({ id: n, label: String(n) }))} />
              </div>
            </div>
            {naming != null && (
              <form onSubmit={save} className="flex gap-1.5 px-3 pt-3 border-t border-[var(--mp-tag)] mt-auto">
                <input autoFocus className={`${FIELD} !h-8 flex-1 min-w-0`} placeholder="저장할 이름" maxLength={100}
                  value={naming} onChange={(e) => setNaming(e.target.value)} />
                <button type="submit" className={`${BTN_PRIMARY} !h-8`} disabled={!naming.trim()}>저장</button>
              </form>
            )}
            <div className={`${naming != null ? '' : 'mt-auto border-t border-[var(--mp-tag)]'} flex gap-1.5 p-3`}>
              <button type="button" className={`${BTN_PRIMARY} flex-1 justify-center`} disabled={busy} onClick={() => run(filters, null)}>
                <Play size={13} />검색
              </button>
              <IconBtn label="조건 저장" onClick={() => setNaming(naming == null ? (result?.title || '') : null)}><Save size={14} /></IconBtn>
              <IconBtn label="초기화" onClick={() => setFilters(BASE)}><RotateCcw size={14} /></IconBtn>
            </div>
          </aside>

          <section className={`${PANEL} flex-1 min-w-0`}>
            <div className="flex items-center gap-2 px-3 py-2 border-b border-[var(--mp-tag)] text-[13px]">
              <span className="font-bold">{result?.title || '결과'}</span>
              {result && <span className="text-xs text-[var(--mp-muted)]">{result.count ?? result.rows.length}종목{result.price_date ? ` · ${result.price_date} 기준` : ''}</span>}
              {busy && <span className="ml-auto text-xs text-[var(--mp-muted)]">검색 중…</span>}
            </div>
            <div className="flex-1 min-h-0 overflow-auto">
              {result?.rows?.length
                ? <MpGrid rows={result.rows} options={{ columns, sortable: true, minWidth: 760, rowKey: 'symbol', rowHeight: 34 }} />
                : <Empty>{result ? '조건에 맞는 종목이 없어요' : '프리셋을 누르거나 조건을 정해 검색해 보세요'}</Empty>}
            </div>
          </section>
        </div>
      </div>
    </WidgetCard>
  );
}
