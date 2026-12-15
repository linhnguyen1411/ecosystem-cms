import {
  LayoutDashboard,
  Users,
  Home,
  MessageSquare,
  Layers,
  Settings as SettingsIcon,
  TrendingUp,
  Building2,
  Newspaper,
  FolderOpen,
  Tags,
  FileSearch,
  Link2,
  UserCircle,
  ScanSearch,
  Globe,
  FileBarChart,
  ShieldCheck,
  ShieldAlert,
  CalendarCheck,
  BarChart3,
  IdCard,
  UserCheck,
  Calculator,
  Activity,
  KeyRound,
  Sparkles,
  Bot,
  RefreshCw,
  Magnet,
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

export function isUserSuperAdmin(user?: AuthUser | null): boolean {
  if (!user) return false;
  return user.role === 'owner' || user.roleKey === 'super_admin';
}

export function isUserTeamLead(user?: AuthUser | null): boolean {
  if (!user) return false;
  return Boolean(user.isTeamLead || user.roleKey === 'team_lead' || user.role === 'company');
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

export function buildPrimaryNavItems(currentUser?: AuthUser | null): NavItemConfig[] {
  const isSuper = isUserSuperAdmin(currentUser);
  const isLead = isUserTeamLead(currentUser);

  const canCrm = isSuper || hasUserPermission(currentUser, 'crm') || hasUserEntitlement(currentUser, 'crm');
  const canLeads = isSuper || hasUserPermission(currentUser, 'investor_leads') || hasUserEntitlement(currentUser, 'investor_leads');
  const canProjects = isSuper || hasUserPermission(currentUser, 'projects.admin');
  const canDistribute = isSuper || hasUserPermission(currentUser, 'property.distribute');
  const canViewings = isSuper || hasUserPermission(currentUser, 'appointments.manage');
  const canAiContent =
    isSuper ||
    hasUserPermission(currentUser, 'ai_content.admin') ||
    hasUserEntitlement(currentUser, 'ai_content');
  const canAutomations = isSuper || hasUserPermission(currentUser, 'automation.admin');
  const canLeadMagnet = isSuper || isLead || hasUserPermission(currentUser, 'property.distribute');
  const canChatbot = canUseInternalWorkspace(currentUser);

  const items: NavItemConfig[] = [
    { id: 'dashboard', label: 'Dashboard tổng quan', icon: LayoutDashboard },
  ];

  if (canCrm) {
    items.push({ id: 'crm', label: 'Khách hàng CRM', icon: Users, badgeKey: 'crm' });
  }

  if (canLeads) {
    items.push({ id: 'investor-leads', label: 'Leads đầu tư', icon: TrendingUp, badgeKey: 'investorLeads' });
  }

  if (canUseInternalWorkspace(currentUser)) {
    items.push({ id: 'short-links', label: 'Short Links', icon: Link2 });
  }

  items.push({ id: 'properties', label: 'Danh sách Bất động sản', icon: Home, badgeKey: 'properties' });

  if (isSuper || isLead) {
    items.push({ id: 'listing-dedupe', label: 'Chống tin trùng', icon: ScanSearch });
  }

  if (canDistribute) {
    items.push({ id: 'moderation', label: 'Kiểm duyệt tin', icon: ShieldAlert });
    items.push({ id: 'reports', label: 'Báo cáo hiệu quả', icon: BarChart3 });
  }

  if (canViewings) {
    items.push({ id: 'viewings', label: 'Lịch xem nhà', icon: CalendarCheck });
  }

  if (canProjects) {
    items.push({ id: 'projects', label: 'Quản trị dự án', icon: Building2 });
  }

  if (canAiContent) {
    items.push({ id: 'ai-content', label: 'AI Content', icon: Sparkles });
  }

  if (canLeadMagnet) {
    items.push({ id: 'lead-magnet-content', label: 'Lead Magnet', icon: Magnet });
  }

  if (canChatbot) {
    items.push({ id: 'chatbot', label: 'Chatbot', icon: Bot });
  }

  if (canAutomations) {
    items.push({ id: 'automations', label: 'Tự động hoá', icon: RefreshCw });
  }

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
  const canSettings = isSuper || hasUserPermission(currentUser, 'settings.system');

  const items: NavItemConfig[] = [];

  if (canTeam) {
    items.push({ id: 'team', label: 'Quản lý Team', icon: Users });
  }

  if (canRbac) {
    items.push({ id: 'rbac', label: 'Phân quyền & Gói', icon: ShieldCheck });
  }

  const accountChildren: NavItemConfig[] = [];
  if (canUsers) {
    accountChildren.push({
      id: 'users',
      label: 'User & Permission',
      icon: ShieldCheck,
      badgeKey: 'users' as const,
    });
    accountChildren.push({ id: 'sales', label: 'Duyệt hồ sơ Sale', icon: UserCheck });
  }
  accountChildren.push({ id: 'sale-portal', label: 'Hồ sơ Sale', icon: IdCard });
  items.push({
    id: 'group-accounts-sale',
    label: 'Người dùng & Sale',
    icon: Users,
    children: accountChildren,
  });

  items.push({ id: 'profile', label: 'Hồ sơ cá nhân', icon: UserCircle });

  if (canIntegrations) {
    items.push({ id: 'integrations', label: 'Tích hợp tài khoản', icon: Layers });
  }

  if (isSuper) {
    items.push({ id: 'ai-keys', label: 'Kho API Key AI', icon: KeyRound });
  }

  if (canSettings) {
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
