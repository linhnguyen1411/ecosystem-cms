import type { AccountTier } from '../../types';

export function getRoleLabel(role: string): string {
  if (role === 'owner') return 'Owner';
  if (role === 'company') return 'Company Admin';
  if (role === 'member') return 'Member';
  return role;
}

export function getRoleBadgeClass(role: string): string {
  if (role === 'owner') return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
  if (role === 'company') return 'border-sky-500/30 bg-sky-500/10 text-sky-300';
  return 'border-slate-700 bg-slate-800/60 text-slate-300';
}

const PAID_ACCOUNT_PLANS = new Set(['pro', 'enterprise', 'platform_root']);

export function resolveAccountTier(params: {
  role?: string;
  accountTier?: string | null;
  activePlan?: string | null;
}): AccountTier {
  const tier = params.accountTier;
  if (tier === 'admin' || tier === 'vip' || tier === 'normal') return tier;
  if (params.role === 'owner' || params.role === 'super_admin' || params.role === 'company') {
    return 'admin';
  }
  if (PAID_ACCOUNT_PLANS.has((params.activePlan || '').toLowerCase())) return 'vip';
  return 'normal';
}

export function getAccountTierLabel(tier?: string | null): string {
  if (tier === 'admin') return 'Admin';
  if (tier === 'vip') return 'Member VIP';
  return 'Member normal';
}

export function getAccountTierBadgeClass(tier?: string | null): string {
  if (tier === 'admin') return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
  if (tier === 'vip') return 'border-rose-500/30 bg-rose-500/10 text-rose-300';
  return 'border-slate-700 bg-slate-800/60 text-slate-300';
}
