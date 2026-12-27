/**
 * NotesWidget — 투자 메모 (/api/notes). 종목에 붙이거나(선택) 종목 없이 쓴다.
 *   쓰기   종목(선택) · 제목(선택) · 내용 · 고정 — 고치기를 누르면 같은 칸에서 고친다
 *   목록   고정 먼저, 최근 고친 순 · 찾기(제목 · 내용) · 종목 거르기 · 고정 켜고 끄기 · 지우기
 * symbol 을 받으면(종목 화면) 그 종목 메모만 보고, 새 메모의 종목 칸도 그 종목으로 채운다.
 */
import { useCallback, useEffect, useState } from 'react';
import { Pencil, Pin, PinOff, Plus, Search, X } from 'lucide-react';
import { confirmDialog, notesAPI, notify } from '../../../common';
import WidgetCard from '../../../common/widget/WidgetCard';
import {
  BTN_GHOST, BTN_PRIMARY, Empty, FIELD, IconBtn, Labeled, PANEL, localTime, rowsOf,
} from './userShared';

const blank = (symbol) => ({ ticker_cd: symbol || '', title: '', content: '', pinned: false });

export default function NotesWidget({ onRemove, symbol }) {
  const [notes, setNotes] = useState(null);
  const [form, setForm] = useState(() => blank(symbol));
  const [editing, setEditing] = useState(null);      // 고치는 메모 id
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setNotes(rowsOf(await notesAPI.getAll(symbol || undefined)));
    } catch (e) {
      notify.fail(e, '메모를 불러오지 못했어요');
      setNotes([]);
    }
  }, [symbol]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (!editing) setForm((f) => ({ ...f, ticker_cd: symbol || '' })); }, [symbol, editing]);

  const reset = () => { setEditing(null); setForm(blank(symbol)); };

  const save = async (e) => {
    e.preventDefault();
    if (!form.content.trim()) return;
    setBusy(true);
    try {
      const body = { ticker_cd: form.ticker_cd.trim(), title: form.title.trim(), content: form.content, pinned: form.pinned };
      if (editing) await notesAPI.update(editing, body);
      else await notesAPI.create(body);
      reset();
      await load();
    } catch (err) {
      notify.fail(err, '메모를 저장하지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  const edit = (n) => {
    setEditing(n.note_id);
    setForm({ ticker_cd: n.ticker_cd || '', title: n.title || '', content: n.content || '', pinned: !!n.pinned });
  };

  const togglePin = async (n) => {
    try {
      await notesAPI.update(n.note_id, { pinned: !n.pinned });
      await load();
    } catch (err) {
      notify.fail(err, '고정을 바꾸지 못했어요');
    }
  };

  const remove = async (n) => {
    if (!(await confirmDialog({ title: '메모 지우기', message: `'${n.title || n.content.slice(0, 20)}' 메모를 지울까요?`, okText: '지우기', danger: true }))) return;
    try {
      await notesAPI.delete(n.note_id);
      if (editing === n.note_id) reset();
      await load();
    } catch (err) {
      notify.fail(err, '메모를 지우지 못했어요');
    }
  };

  const q = query.trim().toLowerCase();
  const shown = (notes || []).filter((n) => !q || `${n.title || ''} ${n.content || ''} ${n.ticker_cd || ''}`.toLowerCase().includes(q));

  return (
    <WidgetCard title={symbol ? `메모 · ${symbol}` : '메모'} source="db" sourceNote="내 계정에만 보여요" onRemove={onRemove}>
      <div className="flex flex-col h-full min-h-0 gap-3 p-3 overflow-y-auto">
        <form onSubmit={save} className={`${PANEL} gap-2 px-3 py-2.5`}>
          <div className="flex flex-wrap items-end gap-2">
            <Labeled label="종목 (선택)"><input className={`${FIELD} !h-8 w-28`} placeholder="005930" maxLength={20} value={form.ticker_cd}
              onChange={(e) => setForm({ ...form, ticker_cd: e.target.value })} /></Labeled>
            <Labeled label="제목 (선택)" className="flex-1 min-w-[160px]"><input className={`${FIELD} !h-8`} maxLength={200} value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })} /></Labeled>
            <label className="flex items-center gap-1.5 h-8 text-xs text-[var(--mp-muted)]">
              <input type="checkbox" checked={form.pinned} onChange={(e) => setForm({ ...form, pinned: e.target.checked })} />고정
            </label>
          </div>
          <Labeled label="내용">
            <textarea className={`${FIELD} !h-auto min-h-[72px] py-1.5 resize-y`} maxLength={20000} value={form.content}
              placeholder="매수 이유, 확인할 지표, 다음 실적 일정…" onChange={(e) => setForm({ ...form, content: e.target.value })} />
          </Labeled>
          <div className="flex justify-end gap-2">
            {editing && <button type="button" className={`${BTN_GHOST} !h-8`} onClick={reset}>취소</button>}
            <button type="submit" className={`${BTN_PRIMARY} !h-8`} disabled={busy || !form.content.trim()}>
              {editing ? <><Pencil size={13} />고치기</> : <><Plus size={13} />남기기</>}
            </button>
          </div>
        </form>

        <section className={PANEL}>
          <div className="flex items-center gap-2 px-3 py-2 border-b border-[var(--mp-tag)]">
            <span className="text-[13px] font-bold flex-1">내 메모 {notes?.length ?? ''}</span>
            <label className="relative">
              <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--mp-muted)]" aria-hidden="true" />
              <input className={`${FIELD} !h-7 w-40 pl-6 text-xs`} placeholder="찾기" aria-label="메모 찾기" value={query}
                onChange={(e) => setQuery(e.target.value)} />
            </label>
          </div>
          {shown.length ? (
            <ul className="flex flex-col">
              {shown.map((n) => (
                <li key={n.note_id} className={`flex gap-3 px-3 py-2.5 border-t border-[var(--mpc-grid)] ${editing === n.note_id ? 'bg-[var(--mp-raised)]' : ''}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-baseline gap-2 text-xs">
                      {n.pinned && <Pin size={11} className="text-[var(--mp-accent)] self-center" aria-label="고정됨" />}
                      {n.ticker_cd && <span className="px-1.5 py-0.5 rounded bg-[var(--mp-tag)] font-semibold">{n.ticker_cd}</span>}
                      {n.title && <span className="font-bold text-[13px] truncate">{n.title}</span>}
                      <span className="ml-auto flex-shrink-0 tabular-nums text-[11px] text-[var(--mp-muted)]">{localTime(n.updated_at)}</span>
                    </div>
                    <p className="mt-1 text-xs whitespace-pre-wrap break-words">{n.content}</p>
                  </div>
                  <div className="flex flex-col gap-0.5 flex-shrink-0">
                    <IconBtn label={n.pinned ? '고정 풀기' : '고정'} onClick={() => togglePin(n)}>{n.pinned ? <PinOff size={12} /> : <Pin size={12} />}</IconBtn>
                    <IconBtn label="고치기" onClick={() => edit(n)}><Pencil size={12} /></IconBtn>
                    <IconBtn label="메모 지우기" onClick={() => remove(n)} danger><X size={12} /></IconBtn>
                  </div>
                </li>
              ))}
            </ul>
          ) : <Empty>{notes == null ? '불러오는 중…' : q ? '찾는 메모가 없어요' : '첫 메모를 남겨 보세요'}</Empty>}
        </section>
      </div>
    </WidgetCard>
  );
}
