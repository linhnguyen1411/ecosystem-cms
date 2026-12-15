import { getAuthToken } from '../../services/api';

export const QUICK_POST_QUERY = 'quickPost=1';

export function buildQuickPostPath(portal: 'admin' | 'member'): string {
  return `${portal === 'admin' ? '/admin' : '/my'}/properties?${QUICK_POST_QUERY}`;
}

/** Public CTA target: go straight to the post screen when signed in, otherwise log in and return there. */
export function resolveQuickPostEntryPath(): string {
  if (!getAuthToken()) {
    return `/dang-nhap?returnTo=${encodeURIComponent(buildQuickPostPath('member'))}`;
  }
  const portal = localStorage.getItem('auth_portal') === 'admin' ? 'admin' : 'member';
  return buildQuickPostPath(portal);
}

/** Only same-origin absolute paths are accepted as post-login destinations. */
export function resolveLoginReturnPath(search: string): string | null {
  const raw = new URLSearchParams(search).get('returnTo');
  if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.includes('\\')) return null;
  return raw;
}

/** Super admins live under /admin, so a member-portal return path must move with them. */
export function normalizeReturnTo(path: string, isSuperAdmin: boolean): string {
  if (isSuperAdmin && path.startsWith('/my/')) return path.replace('/my/', '/admin/');
  return path;
}
