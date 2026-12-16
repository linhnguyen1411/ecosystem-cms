import { apiRequest } from '../../../services/api';

export type SaleProfileStatus = 'unverified' | 'pending' | 'approved' | 'rejected';

export type SaleTeamRef = {
  id: string;
  name: string;
  membership_status?: string;
  is_platform_root?: boolean;
};

export type SaleLimits = {
  max_active: number;
  max_daily: number;
  price_edits_per_day: number;
  edits_per_listing_per_day: number;
  renews_per_day: number;
};

export type SaleUsage = {
  active: number;
  created_24h: number;
  renewals_24h: number;
  edits_24h: number;
  price_edits_24h: number;
};

export type SaleRemaining = {
  max_active: number;
  max_daily: number;
  renews_per_day: number;
};

export type SaleProfile = {
  user_id: string;
  name: string;
  email: string;
  phone: string;
  phone_verified: boolean;
  phone_verified_at?: string | null;
  bio: string;
  avatar_url?: string;
  status: SaleProfileStatus;
  exchange_name?: string;
  areas: string[];
  property_types: string[];
  experience_years: number;
  license_no?: string;
  submitted_at?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  rejection_reason?: string | null;
  teams: SaleTeamRef[];
  role?: string;
  quality?: { score: number; grade: string };
  limits?: SaleLimits;
  usage?: SaleUsage;
  remaining?: SaleRemaining;
};

export type SaleLimitsInfo = {
  score: number;
  grade: string;
  limits: SaleLimits;
  usage: SaleUsage;
  remaining: SaleRemaining;
};

export type SaleProfilePayload = {
  name?: string;
  bio?: string;
  phone?: string;
  exchange_name?: string;
  areas?: string[];
  property_types?: string[];
  experience_years?: number;
  license_no?: string;
};

export type PhoneCodeResult = {
  phone: string;
  expires_in_seconds: number;
  resend_after_seconds: number;
  delivery?: string;
  dev_code?: string;
};

export function getSaleProfile(): Promise<SaleProfile> {
  return apiRequest<SaleProfile>('/api/sales/profile');
}

export function updateSaleProfile(payload: SaleProfilePayload): Promise<SaleProfile> {
  return apiRequest<SaleProfile>('/api/sales/profile', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function submitSaleProfile(): Promise<SaleProfile> {
  return apiRequest<SaleProfile>('/api/sales/profile/submit', { method: 'POST' });
}

export function sendSalePhoneCode(): Promise<PhoneCodeResult> {
  return apiRequest<PhoneCodeResult>('/api/sales/phone/send-code', { method: 'POST' });
}

export function verifySalePhoneCode(code: string): Promise<SaleProfile> {
  return apiRequest<SaleProfile>('/api/sales/phone/verify', {
    method: 'POST',
    body: JSON.stringify({ code }),
  });
}

export function getSaleLimits(): Promise<SaleLimitsInfo> {
  return apiRequest<SaleLimitsInfo>('/api/sales/limits');
}

export type SaleWorkspaceListing = {
  id: string;
  title: string;
  slug?: string | null;
  status: string;
  sale_status: string;
  transaction_type?: string | null;
  property_type?: string | null;
  price: number;
  area_m2: number;
  location?: string | null;
  view_count: number;
  contact_count: number;
  cover_image?: string | null;
  rejection_reason?: string | null;
  is_expired: boolean;
  needs_update: boolean;
  update_reasons: string[];
  expires_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type SaleWorkspaceLead = {
  id: string;
  name: string;
  phone: string;
  status?: string | null;
  source?: string | null;
  city?: string | null;
  budget_range?: string | null;
  interest_type?: string | null;
  property_id?: string | null;
  note?: string | null;
  created_at?: string | null;
};

export type SaleWorkspaceViewing = {
  id: string;
  property_id?: string | null;
  sale_id?: string | null;
  scheduled_at?: string | null;
  status?: string | null;
  result_note?: string | null;
};

export type SaleWorkspaceNotification = {
  id: string;
  type?: string | null;
  title?: string | null;
  body?: string | null;
  link?: string | null;
  is_read: boolean;
  created_at?: string | null;
};

export type SaleWorkspace = {
  user_id: string;
  counts: {
    listings: number;
    available: number;
    pending: number;
    rejected: number;
    expired: number;
    needs_update: number;
    leads: number;
    viewings: number;
    unread_notifications: number;
  };
  listings: SaleWorkspaceListing[];
  leads: SaleWorkspaceLead[];
  viewings: SaleWorkspaceViewing[];
  notifications: SaleWorkspaceNotification[];
};

export function getSaleWorkspace(): Promise<SaleWorkspace> {
  return apiRequest<SaleWorkspace>('/api/sales/workspace');
}

export function listSalesProfiles(params?: { status?: string; search?: string }): Promise<SaleProfile[]> {
  const query = new URLSearchParams();
  if (params?.status && params.status !== 'all') query.set('status', params.status);
  if (params?.search?.trim()) query.set('search', params.search.trim());
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<SaleProfile[]>(`/api/sales${suffix}`);
}

export function approveSaleProfile(userId: string): Promise<SaleProfile> {
  return apiRequest<SaleProfile>(`/api/sales/${encodeURIComponent(userId)}/approve`, {
    method: 'POST',
  });
}

export function rejectSaleProfile(userId: string, reason: string): Promise<SaleProfile> {
  return apiRequest<SaleProfile>(`/api/sales/${encodeURIComponent(userId)}/reject`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

export function verifySalePhone(userId: string, note?: string): Promise<SaleProfile> {
  return apiRequest<SaleProfile>(`/api/sales/${encodeURIComponent(userId)}/verify-phone`, {
    method: 'POST',
    body: JSON.stringify({ note: note || undefined }),
  });
}
