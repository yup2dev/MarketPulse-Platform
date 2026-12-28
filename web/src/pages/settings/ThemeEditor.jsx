/**
 * ThemeEditor — 테마 하나를 만들거나 고친다 (여러 회사 · 통계를 합치거나 나눠 이야기 하나로).
 *
 *   ① 재료   미국 기업 공시(SEC) 의 회사 + 재무 항목, 또는 미국 경제 통계(FRED) 의 계열
 *   ② 계산   쌓기 · 합계 · A ÷ B · 전년 대비
 *   ③ 모양   분기/연간, 막대/선, 추정
 *   ④ 위젯   이름, 내놓을 화면
 *
 * 저장하면 내 위젯이 된다 — 초안 ⇄ 위젯 정의는 widget/registry/themes. 항목 · 계산 선택지는 서버(ThemeSeries 스키마)에서 온다.
 * 오른쪽 미리보기는 실제 위젯(DataWidget)을 같은 정의로 그린 것이다.
 */
import { useEffect, useMemo, useState } from 'react';
import { Eye, RefreshCw, Save, Search, X } from 'lucide-react';
import { API_BASE, apiClient, notify, schemaAPI } from '../../common';
import SymbolAutocomplete from '../../common/components/SymbolAutocomplete';
import { ChipToggle, INPUT_CLS, SegmentedControl, Select } from '../../common/widget';
import { DataWidget } from '../../widget/engine';
import {
  BALANCE_GROUP, MAX_SYMBOLS, THEME_EXAMPLES, THEME_MODEL, canProject, newTheme, themeDefinition, themeDraft, themeProblem, themeSpec,
} from '../../widget/registry/themes';
import useUserWidgetStore from '../../store/userWidgetStore';
import { BTN_PRIMARY, BTN_SECONDARY } from './buttons';
import { ScreenChips, Section } from './parts';

const SOURCES = [{ value: 'sec', label: '미국 기업 실적' }, { value: 'fred', label: '미국 경제 통계' }];
const VIEWS = [{ value: 'bar', label: '막대' }, { value: 'line', label: '선' }];
const KOREAN = /^\d{6}(\.(KS|KQ))?$/;

function Label({ children }) {
  return <div className="text-[11px] font-medium text-gray-400 mb-1">{children}</div>;
}

/** 고른 것들 — 누르면 빠진다 */
function Picked({ values, onChange, empty }) {
  if (!values.length) return <p className="text-[11px] text-gray-600 mt-2">{empty}</p>;
  return (
    <div className="flex flex-wrap gap-1.5 mt-2">
      {values.map((v) => (
        <button
          key={v} type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={`${v} 빼기`}
          className="inline-flex items-center gap-1 px-2 py-1 rounded-full border border-cyan-500 bg-cyan-600/20 text-[11px] font-mono text-white hover:border-red-400"
        >
          {v} <X size={11} />
        </button>
      ))}
    </div>
  );
}

/** 회사 고르기 — 검색해서 고르거나 티커를 치고 Enter (쉼표로 여러 개) */
function CompanyPicker({ values, onChange, empty }) {
  const [typed, setTyped] = useState('');
  const add = (text) => {
    const symbols = text.toUpperCase().split(/[\s,]+/).filter(Boolean);
    setTyped('');
    if (symbols.some((s) => KOREAN.test(s))) { notify.error('미국 상장 종목만 고를 수 있습니다 (SEC 공시 기준)'); return; }
    const next = [...new Set([...values, ...symbols.map((s) => s.replace('.', '-'))])];
    if (next.length > MAX_SYMBOLS.sec) { notify.error(`회사는 ${MAX_SYMBOLS.sec}개까지 고를 수 있습니다`); return; }
    onChange(next);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); add(typed); }}>
      <SymbolAutocomplete compact clearOnSelect value={typed} onChange={setTyped} onSelect={(s) => add(s.symbol)} placeholder="티커 (Enter 로 추가)" />
      <Picked values={values} onChange={onChange} empty={empty} />
    </form>
  );
}

/** FRED 계열 고르기 — 영어 이름으로 찾거나, 아는 계열 ID 를 그대로 추가 */
function SeriesPicker({ values, onChange }) {
  const [text, setText] = useState('');
  const [found, setFound] = useState(null);
  const [busy, setBusy] = useState(false);
  const add = (id) => {
    const next = [...new Set([...values, id.toUpperCase()])];
    if (next.length > MAX_SYMBOLS.fred) { notify.error(`통계는 ${MAX_SYMBOLS.fred}개까지 고를 수 있습니다`); return; }
    onChange(next);
  };
  const search = async (e) => {
    e.preventDefault();
    if (text.trim().length < 2) return;
    setBusy(true);
    try {
      setFound((await apiClient.get(`${API_BASE}/data/fred/FredSearch?query=${encodeURIComponent(text.trim())}`)).results || []);
    } catch (err) {
      setFound([]);
      if (err?.code !== 'empty_data') notify.fail(err, '검색 실패', { provider: 'fred' });
    } finally {
      setBusy(false);
    }
  };
  const id = text.trim();
  return (
    <div>
      <form onSubmit={search} className="flex gap-2">
        <input className={INPUT_CLS} value={text} onChange={(e) => setText(e.target.value)} placeholder="영어로 검색 — credit card, unemployment …" aria-label="통계 검색" />
        <button type="submit" className={BTN_SECONDARY} disabled={busy || id.length < 2}>
          {busy ? <RefreshCw size={13} className="animate-spin" /> : <Search size={13} />} 찾기
        </button>
        <button type="button" className={BTN_SECONDARY} disabled={!/^\w{2,}$/.test(id)} title="FRED 계열 ID 를 그대로 추가" onClick={() => { add(id); setText(''); }}>
          ID 추가
        </button>
      </form>
      {found && (
        <ul className="mt-2 max-h-52 overflow-y-auto rounded border border-gray-800">
          {!found.length && <li className="px-3 py-2 text-[11px] text-gray-500">찾은 통계가 없습니다 — 다른 영어 단어로 찾아 보세요.</li>}
          {found.map((s) => (
            <li key={s.symbol} className="border-t border-gray-800 first:border-t-0">
              <button type="button" onClick={() => add(s.symbol)} disabled={values.includes(s.symbol)} className="w-full px-3 py-2 text-left hover:bg-gray-800 disabled:opacity-40">
                <span className="block text-xs text-gray-200">{s.name}</span>
                <span className="block text-[10px] text-gray-500">
                  <span className="font-mono">{s.symbol}</span> · {[s.frequency, s.unit, s.last_date && `${s.last_date.slice(0, 7)}까지`].filter(Boolean).join(' · ')}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <Picked values={values} onChange={onChange} empty="아직 고른 통계가 없습니다" />
    </div>
  );
}

export default function ThemeEditor({ initial, onDone, onCancel }) {
  const [draft, setDraft] = useState(() => (initial ? themeDraft(initial) : newTheme()));
  const [choices, setChoices] = useState({});      // 서버 선택지 { item, base_item, measure, period }
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState(() => (initial ? { seq: 0, spec: themeSpec(initial) } : null));
  const createWidget = useUserWidgetStore((s) => s.create);
  const updateWidget = useUserWidgetStore((s) => s.update);
  const patch = (p) => setDraft((d) => ({ ...d, ...p }));
  const sec = draft.provider === 'sec';

  useEffect(() => {
    let alive = true;
    schemaAPI.get(draft.provider, THEME_MODEL)
      .then((s) => { if (alive) setChoices(Object.fromEntries((s.params || []).map((p) => [p.name, p.options]))); })
      .catch(() => { if (alive) notify.error('선택지를 불러오지 못했습니다'); });
    return () => { alive = false; };
  }, [draft.provider]);

  const itemGroup = useMemo(() => (choices.item || []).find((o) => o.value === draft.item)?.group, [choices.item, draft.item]);
  const projectable = canProject(draft, itemGroup);
  // 추정을 켠 채 다른 계산 · 항목으로 바꿔도 저장되는 값은 규칙에 맞게
  const definition = () => themeDefinition({ ...draft, projection: draft.projection && projectable });

  const show = (d, def) => setPreview({ seq: Date.now(), spec: themeSpec(def || themeDefinition(d)) });
  const refreshPreview = () => {
    const problem = themeProblem(draft);
    if (problem) { notify.error(problem); return; }
    show(draft, definition());
  };
  const start = (example) => {
    const next = { ...example, widget_id: draft.widget_id, use_yn: draft.use_yn, screens: draft.screens };
    setDraft(next);
    show(next);
  };

  const save = async () => {
    const problem = themeProblem(draft) || (draft.name.trim() ? null : '테마 이름을 입력하세요');
    if (problem) { notify.error(problem); return; }
    setSaving(true);
    try {
      const saved = draft.widget_id ? await updateWidget(draft.widget_id, definition()) : await createWidget(definition());
      notify.success(`'${saved.name}' 저장됨`);
      onDone(saved);
    } catch (e) {
      notify.fail(e, '저장 실패');
    } finally {
      setSaving(false);
    }
  };

  const items = (choices.item || []).map((o) => ({ ...o }));

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-white">{draft.widget_id ? '테마 수정' : '테마 만들기'}</h2>
        <div className="flex items-center gap-2">
          <button type="button" onClick={onCancel} className={BTN_SECONDARY}><X size={13} /> 취소</button>
          <button type="button" onClick={save} disabled={saving} className={BTN_PRIMARY}>
            {saving ? <RefreshCw size={13} className="animate-spin" /> : <Save size={13} />} 저장
          </button>
        </div>
      </div>

      {!draft.widget_id && (
        <div className="flex flex-wrap items-center gap-1.5 mb-4">
          <span className="text-[11px] text-gray-500 mr-1">예시로 시작</span>
          {THEME_EXAMPLES.map((e) => (
            <button
              key={e.name} type="button" onClick={() => start(e)}
              className="px-2.5 py-1 rounded-full text-[11px] border border-gray-700 text-gray-400 hover:border-gray-500 hover:text-gray-200 transition-colors"
            >
              {e.name}
            </button>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_minmax(0,460px)] gap-4 items-start">
        <div className="space-y-4 min-w-0">
          <Section
            step="①" title="재료" hint={sec ? '미국 상장사가 SEC 에 낸 분기 실적에서 회사와 항목을 고릅니다.' : 'FRED(세인트루이스 연준) 의 통계를 골라 분기나 연 평균으로 맞춥니다.'}
            action={<SegmentedControl ariaLabel="출처" value={draft.provider} options={SOURCES} onChange={(v) => { if (v !== draft.provider) patch({ ...newTheme(v), widget_id: draft.widget_id, use_yn: draft.use_yn, name: draft.name, screens: draft.screens }); }} />}
          >
            {sec ? (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label>회사 (최대 {MAX_SYMBOLS.sec}개)</Label>
                  <CompanyPicker values={draft.symbols} onChange={(symbols) => patch({ symbols })} empty="아직 고른 회사가 없습니다" />
                </div>
                <div>
                  <Label>재무 항목</Label>
                  <Select size="md" align="left" value={draft.item} options={items} onChange={(item) => patch({ item })} />
                </div>
              </div>
            ) : (
              <SeriesPicker values={draft.symbols} onChange={(symbols) => patch({ symbols })} />
            )}
          </Section>

          <Section step="②" title="계산" hint={sec ? '모든 회사가 보고한 분기까지만 계산합니다 — 결산월이 달라도 달력 분기로 맞춥니다.' : 'A ÷ B 는 먼저 고른 통계가 A 입니다.'}>
            <SegmentedControl size="md" ariaLabel="계산" value={draft.measure} options={choices.measure} onChange={(measure) => patch({ measure })} />
            {sec && draft.measure === 'ratio' && (
              <div className="grid grid-cols-2 gap-3 mt-4">
                <div>
                  <Label>나눌 회사 (B)</Label>
                  <CompanyPicker values={draft.base_symbols} onChange={(base_symbols) => patch({ base_symbols })} empty="비우면 ① 과 같은 회사" />
                </div>
                <div>
                  <Label>나눌 항목 (B)</Label>
                  <Select size="md" align="left" placeholder="항목 선택" value={draft.base_item} options={items} onChange={(base_item) => patch({ base_item })} />
                </div>
              </div>
            )}
          </Section>

          <Section step="③" title="모양">
            <div className="flex flex-wrap items-end gap-5">
              <div>
                <Label>기간</Label>
                <SegmentedControl size="md" ariaLabel="기간" value={draft.period} options={choices.period} onChange={(period) => patch({ period })} />
              </div>
              <div>
                <Label>차트</Label>
                <SegmentedControl size="md" ariaLabel="차트" value={draft.view} options={VIEWS} onChange={(view) => patch({ view })} />
              </div>
              {projectable && (
                <ChipToggle active={draft.projection} onChange={(projection) => patch({ projection })} title="증가율이 분기마다 절반으로 줄어든다고 본 자체 계산 — 증권사 전망이 아닙니다">
                  내년까지 추정 붙이기
                </ChipToggle>
              )}
            </div>
            {sec && !projectable && (
              <p className="text-[11px] mt-3" style={{ color: 'var(--color-text-muted)' }}>
                {itemGroup === BALANCE_GROUP
                  ? '잔액 항목은 기간 말 값이라 추정을 붙일 수 없습니다.'
                  : '추정은 기간이 연간이고 계산이 회사별 쌓기 · 합계일 때 붙일 수 있습니다.'}
              </p>
            )}
          </Section>

          <Section step="④" title="위젯" hint="저장하면 내 위젯이 되고, 내놓은 화면의 위젯 메뉴에서 그리드에 추가할 수 있습니다.">
            <label htmlFor="theme-name" className="block text-[11px] font-medium text-gray-400 mb-1">이름</label>
            <input
              id="theme-name" type="text" className={`${INPUT_CLS} mb-4`} value={draft.name} maxLength={200}
              placeholder="예: 미국 은행 4사 순이익" onChange={(e) => patch({ name: e.target.value })}
            />
            <Label>내놓을 화면 — 그 화면의 위젯 메뉴 &quot;My Widgets&quot; 에 나옵니다</Label>
            <ScreenChips screens={draft.screens} onChange={(screens) => patch({ screens })} />
          </Section>
        </div>

        <div className="xl:sticky xl:top-[104px] min-w-0">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-gray-300">미리보기</span>
            <button type="button" onClick={refreshPreview} className={BTN_SECONDARY}><Eye size={13} /> 설정 반영</button>
          </div>
          <div className="h-[440px]">
            {preview ? (
              <DataWidget key={preview.seq} spec={preview.spec} />
            ) : (
              <div className="h-full rounded-lg border border-dashed border-gray-700 flex items-center justify-center text-xs text-gray-500">
                재료를 고르고 &quot;설정 반영&quot; 을 누르면 여기에 차트가 나옵니다
              </div>
            )}
          </div>
          <p className="text-[10px] mt-2" style={{ color: 'var(--color-text-muted)' }}>
            처음 부르는 회사는 공시를 받아 오느라 몇 초 걸립니다. 설정을 바꾼 뒤 &quot;설정 반영&quot; 을 누르세요.
          </p>
        </div>
      </div>
    </div>
  );
}
