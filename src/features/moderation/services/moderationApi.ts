import { apiRequest } from '../../../services/api';

export type ModerationReason =
  | 'pending'
  | 'reported'
  | 'expired'
  | 'stale_price'
  | 'missing_images'
  | 'spam_suspect';

export type ModerationReportSummary = {
  id: string;
  reason: string;
  created_at?: string | null;
};

export type ModerationQueueItem = {
  id: string;
  title: string;
  slug?: string;
  status?: string;
  type?: string;
  property_type?: string;
  transaction_type?: string;
  location?: string;
  area?: number;
  price?: number;
  images?: string;
  cover_image?: string;
  gallery_images?: string[];
  description?: string;
  created_at?: string | null;
  updated_at?: string | null;
  expires_at?: string | null;
  public_view_count?: number;
  spam_flags?: string[];
  owner_user_id?: string;
  assigned_sale_id?: string;
  queue_reasons: ModerationReason[];
  open_reports: ModerationReportSummary[];
};

export type ModerationQueue = {
  counts: Record<ModerationReason, number>;
  items: ModerationQueueItem[];
};

export type ModerationPolicy = {
  require_roles: string[];
  exempt_tiers: string[];
};

export type ModerationReport = {
  id: string;
  property_id: string;
  reporter_user_id?: string | null;
  reason: string;
  status: string;
  created_at?: string | null;
  property_title?: string | null;
  property_slug?: string | null;
};

export function getModerationQueue(params?: {
  stale_days?: number;
  limit?: number;
}): Promise<ModerationQueue> {
  const query = new URLSearchParams();
  if (params?.stale_days) query.set('stale_days', String(params.stale_days));
  if (params?.limit) query.set('limit', String(params.limit));
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<ModerationQueue>(`/api/moderation/queue${suffix}`);
}

export function getModerationPolicy(): Promise<ModerationPolicy> {
  return apiRequest<ModerationPolicy>('/api/moderation/policy');
}

export function updateModerationPolicy(policy: ModerationPolicy): Promise<ModerationPolicy> {
  return apiRequest<ModerationPolicy>('/api/moderation/policy', {
    method: 'PUT',
    body: JSON.stringify({
      require_roles: policy.require_roles,
      exempt_tiers: policy.exempt_tiers,
    }),
  });
}

export function submitPropertyForModeration(
  propertyId: string,
  payload?: { reason?: string },
): Promise<ModerationQueueItem> {
  return apiRequest<ModerationQueueItem>(
    `/api/properties/${encodeURIComponent(propertyId)}/submit`,
    { method: 'POST', body: JSON.stringify(payload || {}) },
  );
}

export function approveProperty(
  propertyId: string,
  payload?: { expires_in_days?: number; reason?: string },
): Promise<ModerationQueueItem> {
  return apiRequest<ModerationQueueItem>(
    `/api/properties/${encodeURIComponent(propertyId)}/approve`,
    { method: 'POST', body: JSON.stringify(payload || {}) },
  );
}

export function rejectProperty(propertyId: string, reason: string): Promise<ModerationQueueItem> {
  return apiRequest<ModerationQueueItem>(
    `/api/properties/${encodeURIComponent(propertyId)}/reject`,
    { method: 'POST', body: JSON.stringify({ reason }) },
  );
}

export function listReports(status?: string): Promise<ModerationReport[]> {
  const suffix = status && status !== 'all' ? `?status=${encodeURIComponent(status)}` : '';
  return apiRequest<ModerationReport[]>(`/api/reports${suffix}`);
}

export function updateReportStatus(
  reportId: string,
  status: 'open' | 'resolved' | 'dismissed',
): Promise<ModerationReport> {
  return apiRequest<ModerationReport>(`/api/reports/${encodeURIComponent(reportId)}`, {
    method: 'PUT',
    body: JSON.stringify({ status }),
  });
}
