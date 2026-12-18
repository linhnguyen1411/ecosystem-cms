import React, { useState, useEffect, useMemo, useCallback, FormEvent, Suspense } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AuthUser } from './types';
import {
  cacheClear,
  getAuthToken,
  getCurrentUser,
  getUsers,
  login,
  logout,
  onMustChangePassword,
} from './services/api';
import AppProviders from './app/AppProviders';
import AdminLayout from './app/layouts/AdminLayout';
import LoginPage, { AuthLoadingScreen } from './features/auth/LoginPage';
import MustChangePasswordScreen from './features/auth/MustChangePasswordScreen';
import {
  ACTIVE_TAB_STORAGE_KEY,
  adminTabPath,
  tabFromWorkspacePath,
} from './app/navigation/tabPaths';
import {
  buildPrimaryNavItems,
  buildSecondaryNavItems,
  canManageCmsUsers as canManageCmsUsersFor,
  canManageServiceCms,
  isUserSuperAdmin,
} from './app/navigation/sidebarConfig';
import { resolveLoginReturnPath, normalizeReturnTo } from './features/properties/postEntry';

const SystemSettingsPage = React.lazy(() => import('./features/settings/pages/SystemSettingsPage'));
const AuditLogPage = React.lazy(() => import('./features/audit/pages/AuditLogPage'));
const UsersPermissionsPage = React.lazy(() => import('./features/users/pages/UsersPermissionsPage'));
const ServiceCmsPage = React.lazy(() => import('./features/service-cms/pages/ServiceCmsPage'));
const ServiceReportsPage = React.lazy(() => import('./features/service-cms/pages/ServiceReportsPage'));
const ContentPlanPage = React.lazy(() => import('./features/service-cms/pages/ContentPlanPage'));
const SatelliteArticlesPage = React.lazy(() => import('./features/service-cms/pages/SatelliteArticlesPage'));
const DealVaultPage = React.lazy(() => import('./features/deal-vault/pages/DealVaultPage'));

function ModuleFallback({ label = 'Đang tải…' }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 space-y-3">
      <div className="w-10 h-10 border-4 border-rose-500/20 border-t-rose-500 rounded-full animate-spin" />
      <p className="text-slate-400 text-sm">{label}</p>
    </div>
  );
}

type ToastState = { message: string; type: 'success' | 'error' | 'info' } | null;

function allowedTabsFor(user: AuthUser): Set<string> {
  const allowed = new Set<string>(['dashboard']);
  buildPrimaryNavItems(user).forEach(item => {
    allowed.add(item.id);
    item.children?.forEach(child => allowed.add(child.id));
  });
  buildSecondaryNavItems({ currentUser: user, canManageCmsUsers: canManageCmsUsersFor(user) }).forEach(item => {
    allowed.add(item.id);
    item.children?.forEach(child => allowed.add(child.id));
  });
  return allowed;
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const routeTab = tabFromWorkspacePath(location.pathname);

  const [activeTab, setActiveTab] = useState<string>(() => routeTab || 'dashboard');
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(true);
  const [mustChangePassword, setMustChangePassword] = useState<boolean>(false);
  const [loginEmail, setLoginEmail] = useState<string>('');
  const [loginPassword, setLoginPassword] = useState<string>('');
  const [loginError, setLoginError] = useState<string>('');
  const [adminMenuOpen, setAdminMenuOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [usersCount, setUsersCount] = useState(0);
  const [toast, setToast] = useState<ToastState>(null);

  const isSuper = isUserSuperAdmin(currentUser);
  const portal = isSuper ? 'admin' : 'member';
  const canService = canManageServiceCms(currentUser);
  const canUsers = canManageCmsUsersFor(currentUser);
  const canUseCms = canService || canUsers;
  const allowedTabs = useMemo(
    () => (currentUser ? allowedTabsFor(currentUser) : new Set<string>()),
    [currentUser],
  );

  const showToast = useCallback((message: string, type: 'success' | 'error' | 'info' = 'success') => {
    setToast({ message, type });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const restoreSession = async () => {
      if (!getAuthToken()) {
        setAuthLoading(false);
        return;
      }
      try {
        const user = await getCurrentUser();
        setCurrentUser(user);
        if (user) {
          localStorage.setItem('auth_portal', isUserSuperAdmin(user) ? 'admin' : 'member');
        }
      } catch {
        logout();
      } finally {
        setAuthLoading(false);
      }
    };
    void restoreSession();
  }, []);

  useEffect(() => {
    return onMustChangePassword(() => setMustChangePassword(true));
  }, []);

  useEffect(() => {
    if (currentUser?.must_change_password) setMustChangePassword(true);
  }, [currentUser]);

  useEffect(() => {
    if (!currentUser || !canUseCms) return;
    if (!canManageCmsUsersFor(currentUser)) return;
    getUsers()
      .then(rows => setUsersCount(rows.length))
      .catch(() => undefined);
  }, [currentUser, canUseCms, refreshKey]);

  useEffect(() => {
    if (authLoading) return;
    const isAuthPath = ['/admin/login', '/login', '/register', '/dang-nhap', '/dang-ky'].includes(location.pathname);

    if (!currentUser) {
      if (!isAuthPath) {
        const storedPortal = localStorage.getItem('auth_portal');
        const shouldAdminLogin = storedPortal === 'admin' || location.pathname.startsWith('/admin');
        const fallbackLogin = shouldAdminLogin ? '/admin/login' : '/dang-nhap';
        const returnTo = `${location.pathname}${location.search}`;
        const suffix = returnTo && returnTo !== '/' ? `?returnTo=${encodeURIComponent(returnTo)}` : '';
        navigate(`${fallbackLogin}${suffix}`, { replace: true });
      }
      return;
    }

    if (isAuthPath) {
      const returnTo = resolveLoginReturnPath(location.search);
      navigate(returnTo ? normalizeReturnTo(returnTo, isSuper) : '/admin/dashboard', { replace: true });
      return;
    }

    if (location.pathname.startsWith('/my') || location.pathname === '/dashboard') {
      navigate('/admin/dashboard', { replace: true });
      return;
    }

    if (routeTab === null) {
      navigate('/admin/dashboard', { replace: true });
      return;
    }

    if (!allowedTabs.has(routeTab)) {
      const fallback = allowedTabs.has('dashboard') ? 'dashboard' : 'users';
      navigate(adminTabPath(portal, fallback), { replace: true });
      return;
    }
    setActiveTab(routeTab);
  }, [
    authLoading,
    currentUser,
    location.pathname,
    location.search,
    navigate,
    routeTab,
    allowedTabs,
    isSuper,
    portal,
  ]);

  useEffect(() => {
    if (!currentUser) {
      document.title = 'Đăng nhập | CMS dịch vụ';
      return;
    }
    const labels: Record<string, string> = {
      dashboard: 'Tổng quan dịch vụ',
      'service-houseandlife': 'House & Life',
      'service-bds': 'BĐS',
      'service-varena': 'V-Arena',
      'service-iqkids': 'IQ Kids',
      'service-nongsan': 'Nông Sản Xanh',
      'service-giaitri': 'Giải trí',
      'service-reports': 'Báo cáo dịch vụ',
      'content-plan': 'Kế hoạch 14 ngày',
      'satellite-articles': 'Bài vệ tinh',
      'deal-vault': 'Kho deal & vị trí',
      users: 'Người dùng & quyền',
      audit: 'Nhật ký hoạt động',
      settings: 'Cấu hình hệ thống',
    };
    document.title = labels[activeTab] ? `${labels[activeTab]} | CMS dịch vụ` : 'Quản trị | CMS dịch vụ';
  }, [currentUser, activeTab]);

  useEffect(() => {
    localStorage.setItem(ACTIVE_TAB_STORAGE_KEY, activeTab);
  }, [activeTab]);

  const navigateAfterAuth = (user: AuthUser) => {
    const returnTo = resolveLoginReturnPath(location.search);
    if (returnTo) {
      const target = normalizeReturnTo(returnTo, isUserSuperAdmin(user));
      const targetTab = tabFromWorkspacePath(target.split('?')[0]);
      if (targetTab) setActiveTab(targetTab);
      navigate(target, { replace: true });
      return;
    }
    setActiveTab('dashboard');
    navigate('/admin/dashboard', { replace: true });
  };

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setLoginError('');
    setAuthLoading(true);
    try {
      const loginPortal: 'admin' | 'member' = location.pathname.startsWith('/admin') ? 'admin' : 'member';
      const session = await login(loginEmail, loginPassword, loginPortal);
      cacheClear();
      setLoginPassword('');
      setLoginError('');
      setCurrentUser(session.user);
      window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
      localStorage.setItem('auth_portal', isUserSuperAdmin(session.user) ? 'admin' : 'member');
      if (session.user?.must_change_password) {
        setMustChangePassword(true);
      } else {
        navigateAfterAuth(session.user);
      }
    } catch (error: any) {
      setLoginError(error.message || 'Đăng nhập thất bại.');
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = () => {
    const isSuperAdmin = isSuper || localStorage.getItem('auth_portal') === 'admin';
    const targetPath = isSuperAdmin ? '/admin/login' : '/dang-nhap';
    logout();
    cacheClear();
    localStorage.removeItem(ACTIVE_TAB_STORAGE_KEY);
    localStorage.removeItem('auth_portal');
    setCurrentUser(null);
    setLoginEmail('');
    setLoginPassword('');
    setLoginError('');
    setAdminMenuOpen(false);
    navigate(targetPath, { replace: true });
  };

  const handleRefresh = () => {
    setRefreshing(true);
    setRefreshKey(prev => prev + 1);
    window.setTimeout(() => setRefreshing(false), 400);
  };

  if (authLoading && !currentUser) {
    return <AuthLoadingScreen />;
  }

  if (!currentUser) {
    return (
      <LoginPage
        loginEmail={loginEmail}
        loginPassword={loginPassword}
        loginError={loginError}
        authLoading={authLoading}
        onEmailChange={setLoginEmail}
        onPasswordChange={setLoginPassword}
        onSubmit={handleLogin}
        onRegisterSuccess={(user) => {
          setCurrentUser(user);
          navigateAfterAuth(user);
        }}
      />
    );
  }

  if (mustChangePassword) {
    return (
      <MustChangePasswordScreen
        userEmail={currentUser?.email}
        onSuccess={() => {
          const isSuperAdmin = isSuper || localStorage.getItem('auth_portal') === 'admin';
          const targetPath = isSuperAdmin ? '/admin/login' : '/dang-nhap';
          logout();
          localStorage.removeItem('auth_portal');
          setCurrentUser(null);
          setMustChangePassword(false);
          setLoginEmail('');
          setLoginPassword('');
          setLoginError('');
          showToast('Đổi mật khẩu thành công. Vui lòng đăng nhập lại với mật khẩu mới.', 'success');
          navigate(targetPath, { replace: true });
        }}
      />
    );
  }

  const handleSelectNavTab = (id: string, opts?: { path?: string }) => {
    setActiveTab(id);
    navigate(opts?.path || adminTabPath(portal, id));
  };

  const renderPage = () => {
    if (!canUseCms) {
      return (
        <div className="mx-auto my-12 max-w-lg space-y-3 rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center">
          <h3 className="text-lg font-bold text-white">Truy cập bị giới hạn</h3>
          <p className="text-xs leading-relaxed text-slate-400">
            CMS dịch vụ yêu cầu quyền quản trị cấu hình hệ thống. Vui lòng liên hệ quản trị viên.
          </p>
        </div>
      );
    }
    if (activeTab === 'dashboard') {
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải tổng quan dịch vụ…" />}>
          <ServiceCmsPage onNotify={showToast} onSelectTab={handleSelectNavTab} />
        </Suspense>
      );
    }
    if (activeTab.startsWith('service-') && activeTab !== 'service-reports') {
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải dashboard dịch vụ…" />}>
          <ServiceCmsPage
            serviceKey={activeTab.slice('service-'.length)}
            onNotify={showToast}
            onSelectTab={handleSelectNavTab}
          />
        </Suspense>
      );
    }
    if (activeTab === 'service-reports') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải báo cáo dịch vụ…" />}>
          <ServiceReportsPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'content-plan') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải kế hoạch 14 ngày…" />}>
          <ContentPlanPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'satellite-articles') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải bài vệ tinh…" />}>
          <SatelliteArticlesPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'deal-vault') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải kho deal…" />}>
          <DealVaultPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'audit') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải nhật ký hoạt động…" />}>
          <AuditLogPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'settings') {
      if (!canService) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải cấu hình…" />}>
          <SystemSettingsPage onNotify={showToast} />
        </Suspense>
      );
    }
    if (activeTab === 'users') {
      if (!canUsers) return null;
      return (
        <Suspense fallback={<ModuleFallback label="Đang tải người dùng…" />}>
          <UsersPermissionsPage
            currentUser={currentUser}
            onNotify={showToast}
            onUsersChanged={() => {
              void getUsers().then(rows => setUsersCount(rows.length)).catch(() => undefined);
            }}
          />
        </Suspense>
      );
    }
    return null;
  };

  return (
    <AppProviders>
      <AdminLayout
        toast={toast}
        onDismissToast={() => setToast(null)}
        header={{
          currentUser,
          refreshing,
          onOpenMenu: () => setAdminMenuOpen(true),
          onRefresh: handleRefresh,
          onLogout: handleLogout,
        }}
        sidebar={{
          currentUser,
          activeTab,
          adminMenuOpen,
          canManageCmsUsers: canUsers,
          extraBadges: { users: usersCount },
          onCloseMenu: () => setAdminMenuOpen(false),
          onSelectTab: handleSelectNavTab,
        }}
      >
        <div key={refreshKey}>{renderPage()}</div>
      </AdminLayout>
    </AppProviders>
  );
}
