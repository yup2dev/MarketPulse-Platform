/**
 * AlertBell — 머리줄의 종. 안 읽은 알림 수(/api/alerts/unread)를 붙이고, 누르면 알림 탭(/portfolio?tab=alerts).
 * 5분마다 · 창에 돌아올 때 · 알림 위젯이 바꿨을 때(mp:user-data kind=alerts) 다시 센다.
 */
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { alertAPI } from '../common';

const POLL_MS = 5 * 60 * 1000;

export default function AlertBell() {
  const navigate = useNavigate();
  const [unread, setUnread] = useState(0);

  const load = useCallback(() => {
    alertAPI.getUnread()
      .then((r) => {
        const v = Array.isArray(r?.results) ? r.results[0] : r?.results;
        setUnread(Number(v?.unread) || 0);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    const onData = (e) => { if (e.detail?.kind === 'alerts') load(); };
    const onFocus = () => load();
    window.addEventListener('mp:user-data', onData);
    window.addEventListener('focus', onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener('mp:user-data', onData);
      window.removeEventListener('focus', onFocus);
    };
  }, [load]);

  return (
    <button
      onClick={() => navigate('/portfolio?tab=alerts')}
      title={unread ? `새 알림 ${unread}개` : '알림'}
      aria-label={unread ? `새 알림 ${unread}개` : '알림'}
      className="relative p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/50 transition-colors"
      style={{ color: 'var(--color-text-secondary)' }}
    >
      <Bell size={16} />
      {unread > 0 && (
        <span className="absolute top-1 right-1 min-w-[15px] h-[15px] px-1 rounded-full bg-[#E5484D] text-white text-[9.5px] font-bold leading-[15px] text-center">
          {unread > 99 ? '99+' : unread}
        </span>
      )}
    </button>
  );
}
