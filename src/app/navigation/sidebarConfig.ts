import {
  LayoutDashboard,
  Users,
  MessageSquare,
  Layers,
  Settings as SettingsIcon,
  Newspaper,
  FolderOpen,
  Tags,
  FileSearch,
  UserCircle,
  Globe,
  FileBarChart,
  ShieldCheck,
  CalendarCheck,
  BarChart3,
  Activity,
  KeyRound,
  Sparkles,
  Package,
  Megaphone,
  History,
  Building2,
  Calculator,
} from 'lucide-react';
import type { NavItemConfig } from './navigationTypes';
import type { AuthUser } from '../../types';

export const SEO_SUBMENU: NavItemConfig[] = [
  { id: 'seo-posts', label: 'Bài viết', icon: Newspaper, path: '/admin/seo/posts' },
  { id: 'seo-categories', label: 'Chuyên mục', icon: FolderOpen, path: '/admin/seo/categories' },
  { id: 'seo-tags', label: 'Tags', icon: Tags, path: '/admin/seo/tags' },
  { id: 'seo-audit', label: 'SEO Audit', icon: FileSearch, path: '/admin/seo/audit' },
  { id: 'seo-pillars', label: 'Pillar & Cluster', icon: Layers, path: '/admin/seo/pillars' },
];

export const AGENT_SUBMENU: NavItemConfig[] = [
  { id: 'agent-sources', label: 'Nguồn', icon: Globe, path: '/admin/agents/sources', badgeKey: 'sources' },
  { id: 'agent-runtime', label: 'Runtime', icon: Activity, path: '/admin/agents/runtime' },
  { id: 'agent-reports', label: 'Báo cáo', icon: FileBarChart, path: '/admin/agents/reports' },
  { id: 'agent-notifications', label: 'Thông báo', icon: MessageSquare, path: '/admin/agents/notifications', badgeKey: 'notifications' },
  { id: 'agent-findings', label: 'Lead Intelligence', icon: FileSearch, path: '/admin/agents/findings', badgeKey: 'leadIntelligence' },
];

export const SERVICE_SUBMENU: NavItemConfig[] = [
  { id: 'service-bds', label: 'BĐS', icon: Building2, path: '/admin/services/bds' },
  { id: 'service-varena', label: 'V-Arena', icon: Activity, path: '/admin/services/varena' },
  { id: 'service-farm', label: 'Nông Sản Xanh', icon: Package, path: '/admin/services/farm' },
  { id: 'service-iqkids', label: 'IQ Kids', icon: Sparkles, path: '/admin/services/iqkids' },
];

export function isUserSuperAdmin(user?: AuthUser | null): boolean {
  if (!user) return false;
  return user.role === 'owner' || user.roleKey === 'super_admin';
}

export function isUserTeamLead(user?: AuthUser | null): boolean {
  if (!user) return false;
  return Boolean(user.isTeamLead || user.roleKey === 'team_lead' || user.role === 'company');
}

/** Shared service CMS consoles are admin-only (settings.system). */
export function canManageServiceCms(user?: AuthUser | null): boolean {
  if (!user) return false;
  return isUserSuperAdmin(user) || hasUserPermission(user, 'settings.system');
}

/** CRM/chatbot/team/short-link consoles belong to brokerage staff only —
 *  approved members and self-registered standalone accounts must not see them. */
export function canUseInternalWorkspace(user?: AuthUser | null): boolean {
  if (!user) return false;
  return isUserSuperAdmin(user) || isUserTeamLead(user);
}

export function hasUserPermission(user: AuthUser | null | undefined, permissionKey: string): boolean {
  if (!user) return false;
  if (isUserSuperAdmin(user)) return true;
  const p = user.permissions?.[permissionKey];
  return Boolean(p && p.hasAccess && p.scope !== 'none' && !p.requiresPremiumUpgrade);
}

export function hasUserEntitlement(user: AuthUser | null | undefined, feature: string): boolean {
  if (!user) return false;
  if (isUserSuperAdmin(user)) return true;
  // Platform-root team membership is metadata only — it never grants features.
  return Boolean(user.entitlements?.includes(feature));
}

export function canAccessSeoMenu(user?: AuthUser | null): boolean {
  if (!user) return false;
  return isUserSuperAdmin(user) || hasUserPermission(user, 'seo_blog.admin');
}

export function canAccessAgentMenu(user?: AuthUser | null): boolean {
  if (!user) return false;
  return (
    isUserSuperAdmin(user) ||
    hasUserEntitlement(user, 'agent.*') ||
    hasUserEntitlement(user, 'agent.sources') ||
    hasUserPermission(user, 'agent.sources')
  );
}

/** Shared CMS menu: services overview + 4 service dashboards; no lead/listing items. */
export function buildPrimaryNavItems(currentUser?: AuthUser | null): NavItemConfig[] {
  const items: NavItemConfig[] = [
    { id: 'dashboard', label: 'Tổng quan dịch vụ', icon: LayoutDashboard },
  ];

  if (!canManageServiceCms(currentUser)) return items;

  items.push({ id: 'services', label: 'Dịch vụ', icon: Layers, children: SERVICE_SUBMENU });
  items.push({ id: 'service-reports', label: 'Báo cáo dịch vụ', icon: BarChart3 });
  items.push({ id: 'content-plan', label: 'Kế hoạch 14 ngày', icon: CalendarCheck });
  items.push({ id: 'satellite-articles', label: 'Bài vệ tinh', icon: Newspaper });
  items.push({ id: 'affiliate', label: 'Affiliate', icon: Megaphone });
  items.push({ id: 'deal-vault', label: 'Kho deal & vị trí', icon: Tags });

  return items;
}

export function buildSecondaryNavItems(opts: {
  currentUser?: AuthUser | null;
  canManageWebsiteChat: boolean;
  canManageCmsUsers: boolean;
  canManageTeam?: boolean;
  canManageRbac?: boolean;
  websiteChatBadge?: number;
  chatHistoryBadge?: number;
  usersBadge?: number;
}): NavItemConfig[] {
  const { currentUser, canManageCmsUsers } = opts;
  const isSuper = isUserSuperAdmin(currentUser);
  const isLead = isUserTeamLead(currentUser);

  const canTeam = canUseInternalWorkspace(currentUser) || Boolean(opts.canManageTeam);
  const canRbac = isSuper || opts.canManageRbac || hasUserPermission(currentUser, 'rbac.matrix');
  const canUsers = isSuper || isLead || canManageCmsUsers || hasUserPermission(currentUser, 'user.manage');
  const canIntegrations = isSuper || hasUserPermission(currentUser, 'integrations.system');
  const canService = canManageServiceCms(currentUser);

  const items: NavItemConfig[] = [];

  if (canTeam) {
    items.push({ id: 'team', label: 'Quản lý Team', icon: Users });
  }

  if (canRbac) {
    items.push({ id: 'rbac', label: 'Phân quyền & Gói', icon: ShieldCheck });
  }

  if (canUsers) {
    items.push({
      id: 'users',
      label: 'Người dùng & phân quyền',
      icon: Users,
      badgeKey: 'users' as const,
    });
  }

  items.push({ id: 'profile', label: 'Hồ sơ cá nhân', icon: UserCircle });

  if (canIntegrations) {
    items.push({ id: 'integrations', label: 'Tích hợp tài khoản', icon: Layers });
  }

  if (isSuper) {
    items.push({ id: 'ai-keys', label: 'Kho API Key AI', icon: KeyRound });
  }

  if (canService) {
    items.push({ id: 'site-products', label: 'Sản phẩm vệ tinh', icon: Package });
    items.push({ id: 'audit', label: 'Nhật ký hoạt động', icon: History });
    items.push({ id: 'utilities', label: 'Quản trị tiện ích', icon: Calculator });
    items.push({ id: 'settings', label: 'Cấu hình hệ thống', icon: SettingsIcon });
  }

  return items;
}

/** Extra badge sources not on NavigationCounts API */
export type ExtraNavBadges = {
  websiteChat?: number;
  chatHistory?: number;
  users?: number;
};
