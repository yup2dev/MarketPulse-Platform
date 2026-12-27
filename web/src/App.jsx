import { lazy, Suspense, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import { NotifyHost, DialogHost } from './common';
import ProtectedRoute from './app/ProtectedRoute';
import AppLayout from './app/AppLayout';
import DashboardPage from './pages/dashboard/DashboardPage';
// 대시보드 밖 화면은 들어갈 때 불러온다 (메인 번들에서 뺀다)
const SettingsPage = lazy(() => import('./pages/settings/SettingsPage'));
const Login = lazy(() => import('./pages/auth/Login'));
const Register = lazy(() => import('./pages/auth/Register'));
import ErrorBoundary from './app/ErrorBoundary';
import useAuthStore from './store/authStore';

// 토큰 만료 시 로그인 페이지로 강제 이동하는 가드
function AuthGuard({ children }) {
  const { isAuthenticated, isInitializing } = useAuthStore();
  const location = useLocation();

  useEffect(() => {
    // 로그인 중이거나 로그인/회원가입 페이지면 스킵
    if (isInitializing || location.pathname === '/login' || location.pathname === '/register' || location.pathname.startsWith('/signin')) {
      return;
    }

    // 보호된 페이지인데 로그아웃된 경우 → 명시적으로 로그인 페이지로 이동
    if (!isAuthenticated && !location.pathname.startsWith('/login')) {
      window.location.replace('/login');
    }
  }, [isAuthenticated, isInitializing, location.pathname]);

  return children;
}

function App() {
  const initializeAuth = useAuthStore((s) => s.initializeAuth);

  useEffect(() => {
    initializeAuth();
  }, [initializeAuth]);

  return (
    <ErrorBoundary>
    <Router>
      <NotifyHost />
      <DialogHost />

      <AuthGuard>
      <Suspense fallback={null}>
      <Routes>
        {/* Protected Routes with AppLayout */}
        <Route
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          {/* 화면은 DB 메뉴가 정한다 — 메뉴에 없는 주소(권한 없는 화면 포함)는 DashboardPage 가 홈으로 돌려보낸다 */}
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<DashboardPage />} />
        </Route>

        {/* Auth */}
        <Route path="login" element={<Login />} />
        <Route path="signin" element={<Register />} />
        <Route path="register" element={<Register />} />
      </Routes>
      </Suspense>
      </AuthGuard>
    </Router>
    </ErrorBoundary>
  );
}

export default App;
