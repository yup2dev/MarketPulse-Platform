/**
 * WatchStar — 머리줄 종목 옆의 ☆. 누르면 관심종목(기본 묶음 '관심종목')에 넣고, 채워진 ★ 를 누르면 모든 묶음에서 뺀다.
 * 내 종목 목록(/api/watchlist/my-tickers)은 화면끼리 같이 쓰고, 관심종목 위젯과 mp:user-data 로 서로 알린다.
 */
import { useCallback, useEffect, useState } from 'react';
import { Star } from 'lucide-react';
import { notify, watchlistAPI } from '..';
import useAuthStore from '../../store/authStore';

/** 서버 normalize_code 와 같은 규칙 — 대문자 · .KS/.KQ 떼기 · A005930 → 005930 */
export const normalizeCode = (s) => {
  const c = String(s || '').trim().toUpperCase().replace(/\.(KS|KQ)$/, '');
  return /^A\d{6}$/.test(c) ? c.slice(1) : c;
};

export default function WatchStar({ symbol }) {
  const user = useAuthStore((s) => s.user);
  const [mine, setMine] = useState(null);
  const [busy, setBusy] = useState(false);
  const code = normalizeCode(symbol);

  const load = useCallback(() => {
    watchlistAPI.getMyTickers()
      .then((r) => setMine(new Set((r?.results || []).map(normalizeCode))))
      .catch(() => setMine(new Set()));
  }, []);

  useEffect(() => {
    if (!user) return undefined;
    load();
    const on = (e) => { if (e.detail?.kind === 'watchlist') load(); };
    window.addEventListener('mp:user-data', on);
    return () => window.removeEventListener('mp:user-data', on);
  }, [user, load]);

  if (!user || !code || !mine) return null;
  const on = mine.has(code);

  const toggle = async () => {
    setBusy(true);
    try {
      if (on) await watchlistAPI.quickRemove(code);
      else await watchlistAPI.quickAdd(code);
      setMine((prev) => {
        const next = new Set(prev);
        if (on) next.delete(code); else next.add(code);
        return next;
      });
      window.dispatchEvent(new CustomEvent('mp:user-data', { detail: { kind: 'watchlist' } }));
      notify.success(on ? `${code} 를 관심종목에서 뺐어요` : `${code} 를 관심종목에 담았어요`);
    } catch (e) {
      notify.fail(e, '관심종목을 바꾸지 못했어요');
    } finally {
      setBusy(false);
    }
  };

  return (
    <button type="button" onClick={toggle} disabled={busy} aria-pressed={on}
      title={on ? '관심종목에서 빼기' : '관심종목에 담기'} aria-label={on ? '관심종목에서 빼기' : '관심종목에 담기'}
      className="p-1.5 rounded hover:bg-[var(--mp-raised)] disabled:opacity-50">
      <Star size={15} className={on ? 'text-[#F5C542]' : 'text-[var(--mp-muted)]'} fill={on ? '#F5C542' : 'none'} />
    </button>
  );
}
