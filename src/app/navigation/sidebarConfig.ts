import {
  LayoutDashboard,
  Users,
  Layers,
  Settings as SettingsIcon,
  Newspaper,
  CalendarCheck,
  BarChart3,
  History,
  Building2,
  Activity,
  Sparkles,
  Package,
  Tags,
} from 'lucide-react';
import type { NavItemConfig } from './navigationTypes';
import type { AuthUser } from '../../types';

export const SERVICE_SUBMENU: NavItemConfig[] = [
  { id: 'service-houseandlife', label: 'House & Life', icon: Layers, path: '/admin/services/houseandlife' },
  { id: 'service-bds', label: 'BĐS', icon: Building2, path: '/admin/services/bds' },
  { id: 'service-varena', label: 'V-Arena', icon: Activity, path: '/admin/services/varena' },
  { id: 'service-iqkids', label: 'IQ Kids', icon: Sparkles, path: '/admin/services/iqkids' },
  { id: 'service-nongsan', label: 'Nông Sản Xanh', icon: Package, path: '/admin/services/nongsan' },
  { id: 'service-giaitri', label: 'Giải trí', icon: Tags, path: '/admin/services/giaitri' },
];

export const SHARED_CMS_TABS = [
  'dashboard',
  'service-houseandlife',
  'service-bds',
  'service-varena',
  'service-iqkids',
  'service-nongsan',
  'service-giaitri',
  'service-reports',
  'content-plan',
  'satellite-articles',
  'deal-vault',
  'users',
  'audit',
  'settings',
] as const;

export function isUserSuperAdmin(user?: AuthUser | null): boolean {
  if (!user) return false;
  return user.role === 'owner' || user.roleKey === 'super_admin';
}

export function isUserCompanyManager(user?: AuthUser | null): boolean {
  if (!user) return false;
  return Boolean(user.isTeamLead || user.roleKey === 'team_lead' || user.role === 'company');
}

export function hasUserPermission(user: AuthUser | null | undefined, permissionKey: string): boolean {
  if (!user) return false;
  if (isUserSuperAdmin(user)) return true;
  const p = user.permissions?.[permissionKey];
  return Boolean(p && p.hasAccess && p.scope !== 'none' && !p.requiresPremiumUpgrade);
}

/** Shared service CMS consoles are admin-only (settings.system). */
export function canManageServiceCms(user?: AuthUser | null): boolean {
  if (!user) return false;
  return isUserSuperAdmin(user) || hasUserPermission(user, 'settings.system');
}

export function canManageCmsUsers(user?: AuthUser | null, canManageFlag?: boolean): boolean {
  if (!user) return false;
  return (
    isUserSuperAdmin(user) ||
    isUserCompanyManager(user) ||
    Boolean(canManageFlag) ||
    hasUserPermission(user, 'user.manage')
  );
}

/** Shared CMS menu: service overview + 4 services + reports/plan/articles/deals + admin. */
export function buildPrimaryNavItems(currentUser?: AuthUser | null): NavItemConfig[] {
  const items: NavItemConfig[] = [
    { id: 'dashboard', label: 'Tổng quan dịch vụ', icon: LayoutDashboard, path: '/admin/dashboard' },
  ];

  if (!canManageServiceCms(currentUser)) return items;

  items.push({ id: 'services', label: 'Dịch vụ', icon: Layers, children: SERVICE_SUBMENU });
  items.push({ id: 'service-reports', label: 'Báo cáo dịch vụ', icon: BarChart3 });
  items.push({ id: 'content-plan', label: 'Kế hoạch 14 ngày', icon: CalendarCheck });
  items.push({ id: 'satellite-articles', label: 'Bài vệ tinh', icon: Newspaper });
  items.push({ id: 'deal-vault', label: 'Kho deal & vị trí', icon: Tags });

  return items;
}

export function buildSecondaryNavItems(opts: {
  currentUser?: AuthUser | null;
  canManageCmsUsers?: boolean;
}): NavItemConfig[] {
  const { currentUser, canManageCmsUsers } = opts;
  const items: NavItemConfig[] = [];

  if (canManageCmsUsers || canManageServiceCms(currentUser)) {
    items.push({ id: 'users', label: 'Người dùng & quyền', icon: Users });
  }
  if (canManageServiceCms(currentUser)) {
    items.push({ id: 'audit', label: 'Nhật ký hoạt động', icon: History });
    items.push({ id: 'settings', label: 'Cấu hình hệ thống', icon: SettingsIcon });
  }
  return items;
}

/** Extra badge sources not on NavigationCounts API */
export type ExtraNavBadges = {
  users?: number;
};
