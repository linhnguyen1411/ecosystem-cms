import React, { Suspense } from 'react';
import { Link } from 'react-router-dom';
import { Menu, RefreshCw, Sun, Moon, Zap } from 'lucide-react';
import { SITE } from '../../seo/siteConfig';
import type { AuthUser, AppSettings } from '../../types';
import { useTheme } from '../theme/ThemeContext';
import { isUserSuperAdmin } from '../navigation/sidebarConfig';
import { buildQuickPostPath } from '../../features/properties/postEntry';

const NotificationBell = React.lazy(() => import('../../components/admin/NotificationBell'));

export interface AdminHeaderProps {
  currentUser: AuthUser;
  settings: AppSettings;
  aiStatus?: string;
  aiStatusLabel?: string;
  refreshing: boolean;
  onOpenMenu: () => void;
  onOpenProfile: () => void;
  onRefresh: () => void;
  onLogout: () => void;
}

export default function AdminHeader({
  currentUser,
  settings,
  aiStatus,
  aiStatusLabel,
  refreshing,
  onOpenMenu,
  onOpenProfile,
  onRefresh,
  onLogout,
}: AdminHeaderProps) {
  const { theme, toggleTheme } = useTheme();

  return (
    <header className="sticky top-0 z-30 shrink-0 border-b border-slate-900 bg-slate-950/95 px-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3 sm:px-6 sm:pt-4 sm:pb-4 flex items-center justify-between gap-3 supports-[backdrop-filter]:bg-slate-950/80 supports-[backdrop-filter]:backdrop-blur-xl">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-slate-800 text-slate-300 hover:border-slate-700 hover:text-white lg:hidden"
          aria-label="Mở menu CMS"
        >
          <Menu className="w-5 h-5" />
        </button>
        <img
          src={SITE.logo}
          alt={SITE.name}
          className="hidden h-9 w-auto max-w-[110px] rounded-lg object-contain bg-white/95 p-1 sm:block"
        />
        <div className="min-w-0">
          <h1 className="admin-header-title truncate text-sm sm:text-lg font-bold bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
            Real Estate AI Marketing Agent CMS
          </h1>
          <p className="hidden sm:block text-xs text-slate-500 font-mono">MVP Production Framework v1.0 • Connected • Việt Nam</p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5 sm:gap-4">
        <Link
          to={buildQuickPostPath(isUserSuperAdmin(currentUser) ? 'admin' : 'member')}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-rose-600 px-2.5 text-xs font-bold text-white shadow-sm shadow-rose-950/40 transition-colors hover:bg-rose-500 sm:px-3"
          title="Đăng tin bất động sản"
        >
          <Zap className="h-4 w-4" />
          <span className="hidden sm:inline">Đăng tin</span>
        </Link>

        <button
          type="button"
          onClick={onOpenProfile}
          className="hidden lg:flex flex-col items-end leading-tight rounded-lg px-2 py-1 transition-colors hover:bg-slate-900/60"
          title="Hồ sơ cá nhân"
        >
          <span className="text-xs font-bold text-slate-200">{currentUser.name}</span>
          <span className="text-[11px] text-slate-500 uppercase">
            {currentUser.role}{currentUser.company_name ? ` · ${currentUser.company_name}` : ''}
          </span>
        </button>

        <div className="hidden md:flex items-center gap-2 bg-slate-900/60 px-3 py-1.5 rounded-lg border border-slate-800">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
          </span>
          <span className="text-xs font-semibold text-slate-300">
            AI:{' '}
            <span
              className={`uppercase font-bold ${
                aiStatus === 'Working' ? 'text-rose-400' : 'text-amber-400'
              }`}
              title={settings.ai_mode === 'openai' ? settings.openai_model : settings.ollama_model}
            >
              {aiStatusLabel || 'Đang kiểm tra…'}
            </span>
          </span>
        </div>

        <Suspense fallback={null}>
          <NotificationBell />
        </Suspense>

        <button
          type="button"
          onClick={toggleTheme}
          className="flex h-11 w-11 items-center justify-center rounded-lg border border-transparent text-slate-400 transition-all hover:border-slate-800 hover:bg-slate-900 hover:text-white"
          title={theme === 'dark' ? 'Chuyển sang giao diện Sáng (Light mode)' : 'Chuyển sang giao diện Tối (Dark mode)'}
          aria-label="Đổi giao diện Light/Dark"
        >
          {theme === 'dark' ? (
            <Sun className="w-4 h-4 text-amber-400 hover:rotate-45 transition-transform" />
          ) : (
            <Moon className="w-4 h-4 text-indigo-400 hover:-rotate-12 transition-transform" />
          )}
        </button>

        <button
          type="button"
          onClick={onRefresh}
          className="flex h-11 w-11 items-center justify-center rounded-lg border border-transparent text-slate-400 transition-all hover:border-slate-800 hover:bg-slate-900 hover:text-white"
          disabled={refreshing}
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
        </button>

        <button
          type="button"
          onClick={onLogout}
          className="inline-flex min-h-11 items-center px-3 text-xs font-bold text-slate-300 hover:text-white rounded-lg border border-slate-800 hover:border-rose-500/60 transition-all"
        >
          Logout
        </button>
      </div>
    </header>
  );
}
