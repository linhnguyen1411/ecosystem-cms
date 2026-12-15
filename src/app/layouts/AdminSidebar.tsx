import { useState, type ReactNode } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Bot,
  Newspaper,
  Zap,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { NavigationCountsView, NavItemConfig } from '../navigation/navigationTypes';
import {
  AGENT_SUBMENU,
  SEO_SUBMENU,
  buildPrimaryNavItems,
  buildSecondaryNavItems,
  canAccessAgentMenu,
  canAccessSeoMenu,
  isUserSuperAdmin,
  type ExtraNavBadges,
} from '../navigation/sidebarConfig';
import { AGENT_TAB_TO_PATH, SEO_TAB_TO_PATH, adminTabPath } from '../navigation/tabPaths';
import { buildQuickPostPath } from '../../features/properties/postEntry';
import type { AuthUser } from '../../types';

function resolveBadge(
  item: NavItemConfig,
  counts: NavigationCountsView,
  extra: ExtraNavBadges,
): number | undefined {
  if (!item.badgeKey) return undefined;
  if (item.badgeKey === 'websiteChat') return counts.websiteChat ?? extra.websiteChat ?? 0;
  if (item.badgeKey === 'chatHistory') return counts.chatHistory ?? extra.chatHistory ?? 0;
  if (item.badgeKey === 'users') return extra.users ?? 0;
  return counts[item.badgeKey as keyof NavigationCountsView] ?? 0;
}

export interface AdminSidebarProps {
  currentUser?: AuthUser | null;
  activeTab: string;
  adminMenuOpen: boolean;
  seoMenuOpen: boolean;
  agentMenuOpen: boolean;
  navigationCounts: NavigationCountsView;
  canManageWebsiteChat: boolean;
  canManageCmsUsers: boolean;
  extraBadges: ExtraNavBadges;
  onCloseMenu: () => void;
  onSelectTab: (id: string, opts?: { path?: string; openSeo?: boolean; openAgent?: boolean }) => void;
  onToggleSeoMenu: () => void;
  onToggleAgentMenu: () => void;
}

export default function AdminSidebar({
  currentUser,
  activeTab,
  adminMenuOpen,
  seoMenuOpen,
  agentMenuOpen,
  navigationCounts,
  canManageWebsiteChat,
  canManageCmsUsers,
  extraBadges,
  onCloseMenu,
  onSelectTab,
  onToggleSeoMenu,
  onToggleAgentMenu,
}: AdminSidebarProps) {
  const canSeo = canAccessSeoMenu(currentUser);
  const canAgent = canAccessAgentMenu(currentUser);

  const primary = buildPrimaryNavItems(currentUser);
  const secondary = buildSecondaryNavItems({
    currentUser,
    canManageWebsiteChat,
    canManageCmsUsers,
  });

  const isSuper = isUserSuperAdmin(currentUser);
  const portal = isSuper ? 'admin' : 'member';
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
    const badge = resolveBadge(item, navigationCounts, extraBadges);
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
        {badge !== undefined && badge > 0 && (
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
        className={`fixed inset-y-0 left-0 z-50 w-72 min-h-0 bg-slate-950 border-r border-slate-900 p-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-[max(1rem,env(safe-area-inset-top))] space-y-2 shrink-0 flex flex-col justify-between overflow-y-auto overscroll-contain app-scroll transition-transform duration-200 will-change-transform lg:static lg:z-auto lg:w-64 lg:translate-x-0 ${
          adminMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="space-y-1">
          <Link
            to={buildQuickPostPath(portal)}
            onClick={onCloseMenu}
            className="mb-2 flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-rose-600 px-3 py-2.5 text-sm font-bold text-white shadow-sm shadow-rose-950/40 transition-colors hover:bg-rose-500"
          >
            <Zap className="h-4 w-4" />
            Đăng tin bất động sản
          </Link>
          <div className="px-3 py-2 text-xs font-semibold text-slate-600 tracking-wider uppercase">
            Menu chính
          </div>
          {primary.map(renderNavButton)}

          {canSeo && (
            <div className="pt-1">
              <button
                type="button"
                onClick={onToggleSeoMenu}
                className={`flex min-h-11 w-full items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
                  activeTab.startsWith('seo-')
                    ? 'bg-rose-500/10 border border-rose-500/30 text-rose-400 font-semibold'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-100 border border-transparent'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Newspaper
                    className={`w-4 h-4 ${activeTab.startsWith('seo-') ? 'text-rose-500' : 'text-slate-500'}`}
                  />
                  <span>Nội dung SEO</span>
                </div>
                {seoMenuOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
              </button>
              {seoMenuOpen && (
                <div className="ml-3 mt-1 space-y-0.5 border-l border-slate-800 pl-2">
                  {SEO_SUBMENU.map(item => {
                    const IconComp = item.icon;
                    const isSelected = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          onSelectTab(item.id, {
                            path: SEO_TAB_TO_PATH[item.id] || '/admin/seo/posts',
                            openSeo: true,
                          });
                          onCloseMenu();
                        }}
                        className={`flex min-h-10 w-full items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium transition-all ${
                          isSelected
                            ? 'bg-slate-800 text-white'
                            : 'text-slate-500 hover:bg-slate-900 hover:text-slate-200'
                        }`}
                      >
                        <IconComp className="w-3.5 h-3.5" />
                        {item.label}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {canAgent && (
            <div className="pt-1">
              <button
                type="button"
                onClick={onToggleAgentMenu}
                className={`flex min-h-11 w-full items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
                  activeTab.startsWith('agent-')
                    ? 'bg-rose-500/10 border border-rose-500/30 text-rose-400 font-semibold'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-100 border border-transparent'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Bot
                    className={`w-4 h-4 ${activeTab.startsWith('agent-') ? 'text-rose-500' : 'text-slate-500'}`}
                  />
                  <span>AI Agent</span>
                </div>
                {agentMenuOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
              </button>
              {agentMenuOpen && (
                <div className="ml-3 mt-1 space-y-0.5 border-l border-slate-800 pl-2">
                  {AGENT_SUBMENU.map(item => {
                    const IconComp = item.icon;
                    const isSelected = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          onSelectTab(item.id, {
                            path: AGENT_TAB_TO_PATH[item.id] || '/admin/agents',
                            openAgent: true,
                          });
                          onCloseMenu();
                        }}
                        className={`flex min-h-10 w-full items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium transition-all ${
                          isSelected
                            ? 'bg-slate-800 text-white'
                            : 'text-slate-500 hover:bg-slate-900 hover:text-slate-200'
                        }`}
                      >
                        <IconComp className="w-3.5 h-3.5" />
                        {item.label}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {secondary.map(renderNavButton)}
        </div>
      </aside>
    </>
  );
}
