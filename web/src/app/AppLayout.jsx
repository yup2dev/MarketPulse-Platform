/**
 * AppLayout - Common layout for all authenticated pages
 * Hyperliquid-style header with left-aligned navigation
 */
import { useState, useCallback, useEffect, useMemo } from 'react';
import {
  LayoutDashboard, BarChart3, Briefcase,
  Globe, LogOut, Settings, ChevronDown, Sparkles,
} from 'lucide-react';
import { useNavigate, useLocation, Outlet } from 'react-router-dom';
import { notify, providersAPI } from '../common';
import useAuthStore from '../store/authStore';
import useMenus from '../hooks/useMenus';
import ThemeToggle from '../common/components/ThemeToggle';
import { GlobalWidgetContext } from '../contexts/GlobalWidgetContext';
import { WidgetSyncProvider } from '../contexts/WidgetSyncContext';
import FetcherStatus from './FetcherStatus';
import CopilotPanel from './CopilotPanel';
import AlertBell from './AlertBell';
import { splitMenuPath } from '../widget/registry/urlWidgetMap';
import BrandLogo from '../common/brand/BrandLogo';

const AppLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuthStore();
  // 메뉴 = DB 행 그대로 — 관리자 메뉴는 서버가 역할로 거른다. 하위 메뉴(탭)가 하나뿐이면 드롭다운 없음
  const { menus: rawMenus, loading: menusLoading } = useMenus();
  // 위젯 출처 이름(data_sources.name)을 미리 받아 둔다 — 실패해도 위젯은 provider id 를 보여 준다
  useEffect(() => { providersAPI.list().catch(() => {}); }, []);
  const menus = useMemo(
    () => rawMenus.map((m) => ((m.children || []).length > 1 ? m : { ...m, children: [] })),
    [rawMenus],
  );
  const [hoveredMenu, setHoveredMenu] = useState(null);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const registerWidgets = useCallback(() => {}, []);
  const unregisterWidgets = useCallback(() => {}, []);

  const handleLogout = async () => {
    await logout();
    notify.success('Logged out successfully');
    navigate('/login');
  };

  // menu_path 가 곧 화면 주소다 ('/stock', '/stock?tab=chart')
  const handleMenuNavigate = (menuPath) => navigate(menuPath);

  const isMenuActive = (menuPath) => location.pathname === splitMenuPath(menuPath)[0];

  const isChildActive = (menuPath) => isMenuActive(menuPath)
    && splitMenuPath(menuPath)[1] === new URLSearchParams(location.search).get('tab');

  const contextValue = useMemo(() => ({ registerWidgets, unregisterWidgets }), [registerWidgets, unregisterWidgets]);

  return (
    <GlobalWidgetContext.Provider value={contextValue}>
    <div className="min-h-screen flex flex-col" style={{ backgroundColor: 'var(--color-bg-primary)' }}>
      {/* Fixed Header */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b dark:border-gray-800 border-gray-200" style={{ backgroundColor: 'var(--color-header-bg)' }}>
        <div className="px-6">
          <div className="flex items-center h-14">
            {/* Logo */}
            <button
              type="button"
              aria-label="MarketPulse 홈"
              className="flex items-center cursor-pointer mr-8"
              onClick={() => navigate('/')}
            >
              <BrandLogo size="header" />
            </button>

            {/* Navigation */}
            <nav className="flex items-center gap-0.5 flex-1">
              {menusLoading ? (
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className="h-8 w-20 bg-gray-800/50 rounded animate-pulse" />
                  ))}
                </div>
              ) : (
                menus.map((menu) => {
                  const isActive = isMenuActive(menu.menu_path);
                  return (
                    <div
                      key={menu.menu_id}
                      className="relative"
                      onMouseEnter={() => menu.children?.length > 0 && setHoveredMenu(menu.menu_id)}
                      onMouseLeave={() => setHoveredMenu(null)}
                    >
                      <button
                        onClick={() => handleMenuNavigate(menu.menu_path)}
                        className={`flex items-center gap-1.5 px-3 py-2 text-sm font-medium transition-colors ${
                          isActive ? 'text-cyan-400' : 'hover:text-white dark:hover:text-white'
                        }`}
                        style={!isActive ? { color: 'var(--color-text-secondary)' } : {}}
                      >
                        <span>{menu.menu_name}</span>
                        {menu.children?.length > 0 && (
                          <ChevronDown size={14} className={isActive ? 'text-cyan-400' : 'text-gray-500'} />
                        )}
                      </button>

                      {hoveredMenu === menu.menu_id && menu.children?.length > 0 && (
                        <div className="absolute top-full left-0 mt-1 py-2 rounded-lg shadow-xl min-w-[180px] z-50 dark:border-gray-800 border-gray-200 border" style={{ backgroundColor: 'var(--color-bg-widget)' }}>
                          {menu.children.map((child) => {
                            const childActive = isChildActive(child.menu_path);
                            return (
                              <button
                                key={child.menu_id}
                                onClick={() => { handleMenuNavigate(child.menu_path); setHoveredMenu(null); }}
                                className={`w-full text-left px-4 py-2 text-sm hover:bg-gray-100 dark:hover:bg-gray-800/50 transition-colors ${
                                  childActive ? 'text-cyan-400' : ''
                                }`}
                                style={childActive ? {} : { color: 'var(--color-text-secondary)' }}
                              >
                                {child.menu_name}
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })
              )}

            </nav>

            {/* Right Section */}
            <div className="flex items-center gap-1">
              <button
                onClick={() => setCopilotOpen((v) => !v)}
                title="AI Copilot"
                className={`p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/50 transition-colors ${copilotOpen ? 'text-cyan-400' : ''}`}
                style={copilotOpen ? {} : { color: 'var(--color-text-secondary)' }}
              >
                <Sparkles size={16} />
              </button>
              <AlertBell />
              <FetcherStatus />
              <ThemeToggle />
              <button
                onClick={() => navigate('/settings')}
                title="설정"
                className={`p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/50 transition-colors ${
                  location.pathname === '/settings' ? 'text-cyan-400' : ''
                }`}
                style={location.pathname === '/settings' ? {} : { color: 'var(--color-text-secondary)' }}
              >
                <Settings size={16} />
              </button>
              <div className="flex items-center gap-1.5 ml-2 pl-3 border-l dark:border-gray-800 border-gray-200">
                <div className="flex items-center gap-2 px-2 py-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/50 cursor-pointer transition-colors">
                  <div className="w-6 h-6 rounded-full bg-gradient-to-r from-cyan-500 to-blue-500 flex items-center justify-center">
                    <span className="text-xs font-medium text-white">
                      {(user?.username || user?.email || 'U')[0].toUpperCase()}
                    </span>
                  </div>
                  <span className="text-sm hidden sm:inline" style={{ color: 'var(--color-text-secondary)' }}>
                    {user?.username || user?.email?.split('@')[0]}
                  </span>
                </div>
                <button
                  onClick={handleLogout}
                  className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/50 transition-colors"
                  style={{ color: 'var(--color-text-secondary)' }}
                  title="Logout"
                >
                  <LogOut size={16} />
                </button>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 pt-14">
        <WidgetSyncProvider>
          <Outlet />
        </WidgetSyncProvider>
      </main>
      <CopilotPanel open={copilotOpen} onClose={() => setCopilotOpen(false)} />

      {/* Footer */}
      <footer className="border-t dark:border-gray-800 border-gray-200" style={{ backgroundColor: 'var(--color-header-bg)' }}>
        <div className="px-6 py-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full bg-green-500" />
              <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>Online</span>
            </div>
            <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>© 2026 MarketPulse</span>
          </div>
        </div>
      </footer>
    </div>
    </GlobalWidgetContext.Provider>
  );
};

export default AppLayout;
