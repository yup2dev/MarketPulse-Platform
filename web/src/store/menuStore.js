/**
 * 메뉴 = 화면 목록 (Zustand) — DB menu_management 가 기준이다 (GET /api/menu/hierarchy).
 *
 *   1단계 메뉴   화면. menu_path 가 화면 주소('/stock'), menu_name 이 화면 이름
 *   2단계 메뉴   그 화면의 탭. menu_path 의 ?tab= 값이 탭 id ('/stock?tab=chart')
 *
 * 관리자 메뉴(user_type_cd)는 서버가 역할에 따라 거른다 — 로그인 사용자가 바뀌면 다시 읽는다.
 */
import { create } from 'zustand';
import { API_BASE, apiClient } from '../common';

const useMenuStore = create((set, get) => ({
  menus: [],
  loading: true,
  error: null,
  loadedFor: undefined,   // 마지막으로 읽은 사용자 id — 바뀌면 다시 읽는다

  load: async (userId = null, { force = false } = {}) => {
    if (!force && get().loadedFor === userId && !get().error) return;
    set({ loading: true, error: null, loadedFor: userId });
    try {
      const data = await apiClient.get(`${API_BASE}/menu/hierarchy?pkg_type=MARKETPULSE`);
      set({ menus: data.results || [], loading: false });
    } catch (err) {
      console.error('Error fetching menus:', err);
      set({ menus: [], loading: false, error: err.message });
    }
  },
}));

export default useMenuStore;
