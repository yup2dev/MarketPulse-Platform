import { useEffect } from 'react';
import useMenuStore from '../store/menuStore';
import useAuthStore from '../store/authStore';

/**
 * 헤더 메뉴 · 화면 목록 — DB 메뉴(store/menuStore). 로그인 사용자가 바뀌면 다시 읽는다 (관리자 메뉴).
 * 읽지 못하면 빈 목록 + error (코드에 대신 그릴 목록을 두지 않는다).
 */
export const useMenus = () => {
  const userId = useAuthStore((s) => s.user?.user_id ?? null);
  const { menus, loading, error, load } = useMenuStore();

  useEffect(() => { load(userId); }, [load, userId]);

  return { menus, loading, error, refresh: () => load(userId, { force: true }) };
};

export default useMenus;
