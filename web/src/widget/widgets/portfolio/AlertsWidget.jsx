/**
 * AlertsWidget — 가격 알림 (/api/alerts). 서버가 15분마다(그리고 이 목록을 열 때) 일별 시세로 조건을 본다.
 *   만들기  종목 · 조건(가격 이상 · 이하 · 등락률 +% 이상 · -% 이하) · 기준값 · 메모
 *   목록    지금 값 · 켜고 끄기 · 지우기 — 한 번 울리면 꺼진다 (다시 켜면 또 본다)
 *   기록    울린 알림 — 안 읽은 것은 굵게, '모두 읽음'. 머리줄 종의 숫자와 같다 (mp:user-data)
 *   텔레그램 서버에 봇이 있으면 연결 · 시험 · 해제 — 울린 알림을 텔레그램으로도 받는다 (/api/notify)
 */
import { useCallback, useEffect, useState } from 'react';
import { BellRing, CheckCheck, Plus, Send, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { alertAPI, notify, notifyAPI } from '../../../common';
import WidgetCard from '../../../common/widget/WidgetCard';
import useAuthStore from '../../../store/authStore';
import { MpGrid } from '../../engine';
import {
  BTN_GHOST, BTN_PRIMARY, Empty, FIELD, IconBtn, Labeled, PANEL, Seg, emitUserData, localTime, rowsOf,
} from './userShared';

const CONDITIONS = [
  { id: 'price_above', label: '가격 이상' },
  { id: 'price_below', label: '가격 이하' },
  { id: 'change_up', label: '상승률 ≥' },
  { id: 'change_down', label: '하락률 ≥' },
];
const IS_PCT = (c) => c === 'change_up' || c === 'change_down';
const EMPTY = { ticker_cd: '', condition_type: 'price_above', threshold_value: '', message: '' };

export default function AlertsWidget({ onRemove }) {
  const [alerts, setAlerts] = useState(null);
  const [history, setHistory] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const a = await alertAPI.getAll();             // 목록을 열 때 서버가 조건을 본다 — 기록은 그 다음에 읽는다
      const h = await alertAPI.getHistory(null, 100);
      setAlerts(rowsOf(a));
      setHistory(rowsOf(h));
      if (a?.extra?.fired?.length) emitUserData('alerts');
    } catch (e) {
      notify.fail(e, '알림을 불러오지 못했어요');
      setAlerts([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const create = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await alertAPI.create({
        ticker_cd: form.ticker_cd.trim(), condition_type: form.condition_type,
        threshold_value: Number(form.threshold_value), message: form.message.trim() || undefined,
      });
      setForm({ ...EMPTY, condition_type: form.condition_type });
      await load();
    } catch (err) {
      notify.fail(err, '알림을 만들지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (a) => {
    try {
      await alertAPI.toggle(a.alert_id);
      load();
    } catch (e) {
      notify.fail(e, '바꾸지 못했어요');
    }
  };

  const remove = async (a) => {
    try {
      await alertAPI.delete(a.alert_id);
      setAlerts((xs) => xs.filter((x) => x.alert_id !== a.alert_id));
      setHistory((xs) => xs.filter((x) => x.alert_id !== a.alert_id));
      emitUserData('alerts');
    } catch (e) {
      notify.fail(e, '지우지 못했어요');
    }
  };

  const readAll = async () => {
    try {
      await alertAPI.markRead();
      setHistory((xs) => xs.map((x) => ({ ...x, is_sent: true })));
      emitUserData('alerts');
    } catch (e) {
      notify.fail(e, '처리하지 못했어요');
    }
  };

  const alertCols = [
    { type: 'stock', header: '종목', symbol: 'ticker_cd', name: 'name', width: 160 },
    { header: '조건', field: 'condition_text', wrap: true },
    { type: 'price', header: '종가', field: 'price', currency: 'currency', align: 'right' },
    { type: 'change', header: '등락률', field: 'change_pct', align: 'right' },
    { type: 'muted', header: '기준일', field: 'price_date', width: 96 },
    {
      id: 'active', header: '상태', width: 72, sortable: false,
      render: (r) => (
        <button type="button" onClick={() => toggle(r)} aria-pressed={!!r.is_active}
          className={`px-2 h-6 rounded text-[11px] font-semibold ${r.is_active ? 'bg-[#14201A] text-[#3FC27A]' : 'bg-[var(--mp-raised)] text-[var(--mp-muted)]'}`}>
          {r.is_active ? '켜짐' : '꺼짐'}
        </button>
      ),
    },
    { id: 'del', header: '', width: 40, sortable: false,
      render: (r) => <IconBtn label="알림 지우기" onClick={() => remove(r)} danger><X size={12} /></IconBtn> },
  ];

  const unread = history.filter((h) => !h.is_sent).length;
  const pct = IS_PCT(form.condition_type);

  return (
    <WidgetCard title="알림" source="db" sourceNote="일별 시세로 15분마다 확인 · 한 번 울리면 꺼져요" onRemove={onRemove}>
      <div className="flex flex-col h-full min-h-0 gap-3 p-3 overflow-y-auto">
        <form onSubmit={create} className={`${PANEL} !flex-row flex-wrap items-end gap-2 px-3 py-2.5`}>
          <Labeled label="종목"><input className={`${FIELD} !h-8 w-28`} placeholder="005930" maxLength={20} value={form.ticker_cd}
            onChange={(e) => setForm({ ...form, ticker_cd: e.target.value })} /></Labeled>
          <Labeled label="조건" group>
            <Seg label="조건" size="sm" value={form.condition_type} onChange={(c) => setForm({ ...form, condition_type: c })} items={CONDITIONS} />
          </Labeled>
          <Labeled label={pct ? '기준 (%)' : '기준 가격'}>
            <input className={`${FIELD} !h-8 w-28 text-right`} type="number" min="0" step="any" value={form.threshold_value}
              onChange={(e) => setForm({ ...form, threshold_value: e.target.value })} />
          </Labeled>
          <Labeled label="메모" className="flex-1 min-w-[140px]">
            <input className={`${FIELD} !h-8`} maxLength={300} value={form.message} placeholder="선택"
              onChange={(e) => setForm({ ...form, message: e.target.value })} />
          </Labeled>
          <button type="submit" className={`${BTN_PRIMARY} !h-8`}
            disabled={busy || !form.ticker_cd.trim() || !(Number(form.threshold_value) > 0)}>
            <Plus size={13} />만들기
          </button>
        </form>

        <section className={PANEL}>
          <div className="px-3 py-2 text-[13px] font-bold border-b border-[var(--mp-tag)]">내 알림 {alerts?.length ?? ''}</div>
          {alerts?.length
            ? <MpGrid rows={alerts} options={{ columns: alertCols, sortable: true, minWidth: 620, rowKey: 'alert_id', rowClassName: (r) => (r.is_active ? '' : 'opacity-60') }} />
            : <Empty>{alerts ? '종목과 조건을 넣어 알림을 만들어 보세요' : '불러오는 중…'}</Empty>}
        </section>

        <TelegramLink />

        <section className={PANEL}>
          <div className="flex items-center gap-2 px-3 py-2 border-b border-[var(--mp-tag)]">
            <BellRing size={13} className="text-[var(--mp-muted)]" aria-hidden="true" />
            <span className="text-[13px] font-bold flex-1">울린 기록 {unread > 0 && <span className="ml-1 text-[var(--mp-accent)]">새 {unread}</span>}</span>
            {unread > 0 && (
              <button type="button" className={`${BTN_GHOST} !h-7 !text-xs`} onClick={readAll}><CheckCheck size={12} />모두 읽음</button>
            )}
          </div>
          {history.length ? (
            <ul className="flex flex-col">
              {history.map((h) => (
                <li key={h.history_id} className={`flex items-baseline gap-3 px-3 py-2 border-t border-[var(--mpc-grid)] text-xs ${h.is_sent ? 'text-[var(--mp-muted)]' : 'font-semibold'}`}>
                  <span className="w-[120px] flex-shrink-0 tabular-nums">{localTime(h.triggered_at)}</span>
                  <span className="w-[64px] flex-shrink-0">{h.ticker_cd || (h.condition_type === 'batch' ? '배치' : '')}</span>
                  <span className="flex-1 min-w-0">{h.message}</span>
                </li>
              ))}
            </ul>
          ) : <Empty>아직 울린 알림이 없어요</Empty>}
        </section>
      </div>
    </WidgetCard>
  );
}

/** t.me 링크 → 텔레그램 웹 주소 (PC 에 텔레그램 앱이 없으면 t.me 의 START BOT(tg://)이 아무 일도 하지 않는다) */
function webTelegramUrl(url) {
  try {
    const u = new URL(url);
    const domain = u.pathname.replace(/^\//, '');
    const start = u.searchParams.get('start') || '';
    return `https://web.telegram.org/k/#?tgaddr=${encodeURIComponent(`tg://resolve?domain=${domain}&start=${start}`)}`;
  } catch {
    return null;
  }
}

/** 연결 링크를 받은 뒤 보이는 도움말 — 휴대폰 QR · 텔레그램 웹 · 링크 직접 열기. QR 은 브라우저에서 그린다 (코드를 밖으로 보내지 않는다) */
function LinkHelp({ url }) {
  const web = webTelegramUrl(url);
  const A = 'font-semibold text-[var(--mp-accent)] underline';
  const [copied, setCopied] = useState(false);
  let command = null;
  try {
    const start = new URL(url).searchParams.get('start');
    if (start) command = `/start ${start}`;
  } catch { /* 링크가 이상하면 이 줄을 숨긴다 */ }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="basis-full flex flex-wrap items-center gap-3 pt-1 text-xs text-[var(--mp-muted)]">
      <div className="p-1.5 bg-white rounded"><QRCodeSVG value={url} size={96} /></div>
      <ol className="flex-1 min-w-[200px] list-decimal pl-4 space-y-0.5">
        <li><b>휴대폰</b>: 카메라로 QR 을 찍어 텔레그램을 열어요</li>
        <li><b>PC</b>: <a href={url} target="_blank" rel="noopener noreferrer" className={A}>텔레그램 앱으로 열기</a>
          {web && <> · 앱이 없으면 <a href={web} target="_blank" rel="noopener noreferrer" className={A}>텔레그램 웹으로 열기</a></>}</li>
        <li>봇 대화창에서 <b>시작(START)</b> 을 누르면 연결돼요 — 30분 안에. 이 창으로 돌아오면 바로 반영돼요</li>
        {command && (
          <li>
            그래도 &quot;연결하려면…&quot; 이라고 답하면 (이미 봇과 대화한 적이 있을 때) 봇에게 이 글을 그대로 보내세요{' '}
            <code className="px-1 rounded bg-[var(--mp-tag)] text-[var(--mp-text)] select-all">{command}</code>{' '}
            <button type="button" className={A} onClick={copy}>{copied ? '복사됨' : '복사'}</button>
          </li>
        )}
      </ol>
    </div>
  );
}

/** 텔레그램 연결 줄 — 서버에 봇이 없으면 사용자에게는 그리지 않고, 관리자에게만 '토큰 없음' 안내를 보인다.
 *  연결 링크를 연 뒤 이 창으로 돌아오면 다시 확인한다 */
function TelegramLink() {
  const isAdmin = useAuthStore((s) => s.user?.role === 'admin');
  const [st, setSt] = useState(null);     // { available, linked, enabled, label }
  const [busy, setBusy] = useState(false);
  const [linkUrl, setLinkUrl] = useState(null);   // 방금 받은 연결 링크 (30분 유효)

  const load = useCallback(async () => {
    try {
      const r = await notifyAPI.telegram();
      setSt(Array.isArray(r?.results) ? r.results[0] : r?.results);
    } catch {
      setSt(null);
    }
  }, []);

  useEffect(() => {
    load();
    window.addEventListener('focus', load);
    return () => window.removeEventListener('focus', load);
  }, [load]);

  // 링크를 받은 뒤 휴대폰으로 연결하면 이 창에 focus 가 오지 않는다 — 연결될 때까지 (최대 30분) 3초마다 확인
  const waiting = Boolean(linkUrl) && !(st?.linked && st?.enabled);
  useEffect(() => {
    if (!waiting) return undefined;
    const id = setInterval(load, 3000);
    const stop = setTimeout(() => setLinkUrl(null), 30 * 60 * 1000);
    return () => { clearInterval(id); clearTimeout(stop); };
  }, [waiting, load]);

  const run = async (fn, ok) => {
    setBusy(true);
    try {
      await fn();
      if (ok) notify.success(ok);
      await load();
    } catch (e) {
      notify.fail(e, '텔레그램 요청이 실패했어요');
    } finally {
      setBusy(false);
    }
  };

  // 창은 클릭한 순간에 연다 — 서버 응답을 기다린 뒤 열면 브라우저가 팝업으로 막는다.
  // 막혀도 화면에 링크를 남겨 직접 누를 수 있게 한다
  const link = async () => {
    const win = window.open('', '_blank');
    setBusy(true);
    try {
      const r = await notifyAPI.linkTelegram();
      const url = (Array.isArray(r?.results) ? r.results[0] : r?.results)?.url;
      if (!url) throw new Error('연결 링크를 받지 못했어요');
      setLinkUrl(url);
      if (win) {
        win.opener = null;
        win.location.href = url;
      }
    } catch (e) {
      win?.close();
      notify.fail(e, '텔레그램 요청이 실패했어요');
    } finally {
      setBusy(false);
    }
  };

  if (!st) return null;
  if (!st.available) {
    if (!isAdmin) return null;
    return (
      <section className={`${PANEL} !flex-row flex-wrap items-center gap-2 px-3 py-2`}>
        <Send size={13} className="text-[var(--mp-muted)]" aria-hidden="true" />
        <span className="text-[13px] font-bold">텔레그램</span>
        <span className="flex-1 min-w-[160px] text-xs text-[var(--mp-muted)]">
          꺼져 있어요 — 서버 .env 에 TELEGRAM_BOT_TOKEN(@BotFather 로 만든 봇 토큰)을 넣고 앱을 다시 켜면 연결 버튼이 생겨요 (관리자에게만 보이는 안내)
        </span>
      </section>
    );
  }
  const on = st.linked && st.enabled;
  return (
    <section className={`${PANEL} !flex-row flex-wrap items-center gap-2 px-3 py-2`}>
      <Send size={13} className="text-[var(--mp-muted)]" aria-hidden="true" />
      <span className="text-[13px] font-bold">텔레그램</span>
      <span className="flex-1 min-w-[160px] text-xs text-[var(--mp-muted)]">
        {on ? `${st.label || '연결됨'} 으로 알림을 보내요` : st.linked ? '꺼져 있어요 (봇에서 /stop 했거나 봇을 차단함) — 다시 연결하세요' : '연결하면 울린 알림을 텔레그램으로도 받아요'}
      </span>
      {on && <button type="button" className={`${BTN_GHOST} !h-7 !text-xs`} disabled={busy} onClick={() => run(notifyAPI.testTelegram, '시험 메시지를 보냈어요')}>시험</button>}
      {st.linked && <button type="button" className={`${BTN_GHOST} !h-7 !text-xs`} disabled={busy} onClick={() => run(notifyAPI.unlinkTelegram, '연결을 해제했어요')}>해제</button>}
      {!on && <button type="button" className={`${BTN_PRIMARY} !h-7 !text-xs`} disabled={busy} onClick={link}>{st.linked ? '다시 연결' : '연결'}</button>}
      {!on && linkUrl && <LinkHelp url={linkUrl} />}
    </section>
  );
}
