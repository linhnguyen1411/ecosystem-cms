/** Tab ↔ path maps for the shared service CMS. */

export const SERVICE_TAB_TO_PATH: Record<string, string> = {
  'service-houseandlife': '/admin/services/houseandlife',
  'service-bds': '/admin/services/bds',
  'service-varena': '/admin/services/varena',
  'service-iqkids': '/admin/services/iqkids',
  'service-nongsan': '/admin/services/nongsan',
  'service-giaitri': '/admin/services/giaitri',
};

export const SERVICE_PATH_TO_TAB: Record<string, string> = Object.fromEntries(
  Object.entries(SERVICE_TAB_TO_PATH).map(([tab, path]) => [path, tab]),
);

export const MENU_TAB_TO_SLUG: Record<string, string> = {
  dashboard: 'dashboard',
  'service-reports': 'service-reports',
  'content-plan': 'content-plan',
  'satellite-articles': 'satellite-articles',
  'deal-vault': 'deal-vault',
  users: 'users',
  audit: 'audit',
  settings: 'settings',
};

export const MENU_SLUG_TO_TAB: Record<string, string> = Object.fromEntries(
  Object.entries(MENU_TAB_TO_SLUG).map(([tab, slug]) => [slug, tab]),
);

export type WorkspacePortal = 'admin' | 'member';

export function adminTabPath(portal: WorkspacePortal, tab: string): string {
  if (SERVICE_TAB_TO_PATH[tab]) return SERVICE_TAB_TO_PATH[tab];
  const slug = MENU_TAB_TO_SLUG[tab] || MENU_TAB_TO_SLUG.dashboard;
  return `/${portal === 'admin' ? 'admin' : 'my'}/${slug}`;
}

/** Reverse of adminTabPath. Returns null for unknown/legacy routes. */
export function tabFromWorkspacePath(pathname: string): string | null {
  if (pathname === '/admin' || pathname === '/my' || pathname === '/dashboard') return 'dashboard';
  if (SERVICE_PATH_TO_TAB[pathname]) return SERVICE_PATH_TO_TAB[pathname];
  if (pathname === '/admin/services' || pathname === '/my/services') return 'dashboard';
  const match = /^\/(?:admin|my)\/([a-z0-9-]+)$/.exec(pathname);
  if (!match) return null;
  return MENU_SLUG_TO_TAB[match[1]] || null;
}

export const ACTIVE_TAB_STORAGE_KEY = 'real_estate_ai_active_tab';

export function normalizeStoredTab(tab: string): string {
  if (!tab || !MENU_TAB_TO_SLUG[tab]) return 'dashboard';
  return tab;
}
