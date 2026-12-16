import { Menu, RefreshCw, Sun, Moon } from 'lucide-react';
import type { AuthUser } from '../../types';
import { useTheme } from '../theme/ThemeContext';

export interface AdminHeaderProps {
  currentUser: AuthUser;
  refreshing: boolean;
  onOpenMenu: () => void;
  onRefresh: () => void;
  onLogout: () => void;
}

function roleLabel(user: AuthUser): string {
  if (user.role === 'owner') return 'Chủ hệ thống';
  if (user.roleKey === 'super_admin' || user.role === 'super_admin') return 'Quản trị viên';
  if (user.role === 'company') return 'Quản lý công ty';
  return 'Thành viên';
}

export default function AdminHeader({
  currentUser,
  refreshing,
  onOpenMenu,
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
        <div className="min-w-0">
          <h1 className="admin-header-title truncate text-sm sm:text-lg font-bold bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
            CMS dịch vụ
          </h1>
          <p className="hidden sm:block text-xs text-slate-500">Quản trị nội dung & đo lường 4 dịch vụ</p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
        <div className="hidden lg:flex flex-col items-end leading-tight rounded-lg px-2 py-1">
          <span className="max-w-[180px] truncate text-xs font-bold text-slate-200">{currentUser.name}</span>
          <span className="text-[11px] text-slate-500">
            {roleLabel(currentUser)}{currentUser.company_name ? ` · ${currentUser.company_name}` : ''}
          </span>
        </div>

        <button
          type="button"
          onClick={toggleTheme}
          className="flex h-11 w-11 items-center justify-center rounded-lg border border-transparent text-slate-400 transition-all hover:border-slate-800 hover:bg-slate-900 hover:text-white"
          title={theme === 'dark' ? 'Chuyển sang giao diện Sáng' : 'Chuyển sang giao diện Tối'}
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
          aria-label="Tải lại dữ liệu"
          title="Tải lại dữ liệu"
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
        </button>

        <button
          type="button"
          onClick={onLogout}
          className="inline-flex min-h-11 items-center px-3 text-xs font-bold text-slate-300 hover:text-white rounded-lg border border-slate-800 hover:border-rose-500/60 transition-all"
        >
          Đăng xuất
        </button>
      </div>
    </header>
  );
}
