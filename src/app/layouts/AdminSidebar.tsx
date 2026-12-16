import { useState, type ReactNode } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { NavItemConfig } from '../navigation/navigationTypes';
import {
  buildPrimaryNavItems,
  buildSecondaryNavItems,
  canManageCmsUsers as canManageCmsUsersFor,
  type ExtraNavBadges,
} from '../navigation/sidebarConfig';
import { adminTabPath } from '../navigation/tabPaths';
import type { AuthUser } from '../../types';

export interface AdminSidebarProps {
  currentUser?: AuthUser | null;
  activeTab: string;
  adminMenuOpen: boolean;
  canManageCmsUsers: boolean;
  extraBadges: ExtraNavBadges;
  onCloseMenu: () => void;
  onSelectTab: (id: string, opts?: { path?: string }) => void;
}

export default function AdminSidebar({
  currentUser,
  activeTab,
  adminMenuOpen,
  canManageCmsUsers,
  extraBadges,
  onCloseMenu,
  onSelectTab,
}: AdminSidebarProps) {
  const primary = buildPrimaryNavItems(currentUser);
  const secondary = buildSecondaryNavItems({
    currentUser,
    canManageCmsUsers: canManageCmsUsersFor(currentUser, canManageCmsUsers),
  });
  const portal = 'admin';
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});

  const renderNavButton = (item: NavItemConfig): ReactNode => {
    const IconComp = item.icon;
    if (item.children && item.children.length > 0) {
      const childActive = item.children.some(child => child.id === activeTab);
      const isOpen = openGroups[item.id] ?? childActive;
      return (
        <div key={item.id}>
          <button
            type="button"
            onClick={() => setOpenGroups(prev => ({ ...prev, [item.id]: !isOpen }))}
            className={`flex min-h-11 w-full items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
              childActive
                ? 'bg-rose-500/10 border border-rose-500/30 text-rose-400 font-semibold'
                : 'text-slate-400 hover:bg-slate-900 hover:text-slate-100 border border-transparent'
            }`}
          >
            <div className="flex items-center gap-3">
              <IconComp
                className={`w-4 h-4 ${childActive ? 'text-rose-500' : 'text-slate-500'}`}
              />
              <span>{item.label}</span>
            </div>
            {isOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
          </button>
          {isOpen && (
            <div className="ml-3 mt-1 space-y-0.5 border-l border-slate-800 pl-2">
              {item.children.map(child => renderNavButton(child))}
            </div>
          )}
        </div>
      );
    }

    const isSelected = activeTab === item.id;
    const badge =
      item.id === 'users' && extraBadges.users !== undefined && extraBadges.users > 0
        ? extraBadges.users
        : undefined;
    return (
      <button
        key={item.id}
        type="button"
        onClick={() => {
          onSelectTab(item.id, { path: item.path || adminTabPath(portal, item.id) });
          onCloseMenu();
        }}
        className={`flex min-h-11 w-full items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all group ${
          isSelected
            ? 'bg-rose-500/10 border border-rose-500/30 text-rose-400 font-semibold'
            : 'text-slate-400 hover:bg-slate-900 hover:text-slate-100 border border-transparent'
        }`}
      >
        <div className="flex items-center gap-3">
          <IconComp
            className={`w-4 h-4 transition-transform group-hover:scale-110 ${
              isSelected ? 'text-rose-500' : 'text-slate-500'
            }`}
          />
          <span>{item.label}</span>
        </div>
        {badge !== undefined && (
          <span
            className={`text-xs px-2 py-0.5 rounded-full ${
              isSelected ? 'bg-rose-600 text-white' : 'bg-slate-900 text-slate-400'
            }`}
          >
            {badge}
          </span>
        )}
      </button>
    );
  };

  return (
    <>
      {adminMenuOpen && (
        <button
          type="button"
          aria-label="Đóng menu CMS"
          onClick={onCloseMenu}
          className="fixed inset-0 z-40 bg-slate-950/70 backdrop-blur-sm lg:hidden"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-72 min-h-0 bg-slate-950 border-r border-slate-900 p-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-[max(1rem,env(safe-area-inset-top))] space-y-2 shrink-0 flex flex-col overflow-y-auto overscroll-contain app-scroll transition-transform duration-200 will-change-transform lg:static lg:z-auto lg:w-64 lg:translate-x-0 ${
          adminMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="space-y-1">
          <div className="px-3 py-2 text-xs font-semibold text-slate-600 tracking-wider uppercase">
            Nghiệp vụ dịch vụ
          </div>
          {primary.map(renderNavButton)}

          {secondary.length > 0 && (
            <>
              <div className="px-3 pb-1 pt-4 text-xs font-semibold text-slate-600 tracking-wider uppercase">
                Quản trị
              </div>
              {secondary.map(renderNavButton)}
            </>
          )}
        </div>
      </aside>
    </>
  );
}
