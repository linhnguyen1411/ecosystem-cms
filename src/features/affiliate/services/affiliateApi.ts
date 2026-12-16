import { apiRequest } from '../../../services/api';

export type AffiliateProduct = {
  id: string;
  name: string;
  provider?: string | null;
  url?: string | null;
  status: string;
  service_key?: string;
  commission_note?: string;
  revenue_note?: string;
  revenue_amount?: number | null;
  revenue_currency?: string | null;
  revenue_recorded?: number | null;
  revenue_recorded_status?: string;
  revenue_evidence_present?: boolean;
  metadata?: Record<string, unknown> | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type AffiliateLink = {
  id: string;
  product_id?: string | null;
  slug: string;
  target_url: string;
  context_key?: string | null;
  status: string;
  service_key?: string;
  position?: string;
  commission_note?: string;
  revenue_note?: string;
  revenue_amount?: number | null;
  revenue_currency?: string | null;
  revenue_recorded?: number | null;
  revenue_recorded_status?: string;
  revenue_evidence_present?: boolean;
  clicks?: number;
  real_clicks?: number;
  sample_clicks?: number;
  created_at?: string | null;
  product?: { id: string; name: string; provider?: string | null } | null;
};

export type AffiliateClicksReport = {
  period: { from: string; to: string; days: number; site_key: string };
  total_clicks: number;
  by_link: Array<{
    link_id: string;
    slug: string;
    product_id?: string | null;
    product_name?: string | null;
    context_key?: string | null;
    clicks: number;
    last_click_at?: string | null;
  }>;
  by_product: Array<{ product_id?: string | null; product_name: string; clicks: number }>;
  by_context: Array<{ context_key?: string | null; clicks: number }>;
};

export function listAffiliateProducts(): Promise<AffiliateProduct[]> {
  return apiRequest<AffiliateProduct[]>('/api/affiliate/products');
}

export type AffiliateProductPayload = {
  name?: string;
  provider?: string;
  url?: string;
  status?: string;
  service_key?: string;
  commission_note?: string;
  revenue_note?: string;
  revenue_amount?: number;
  revenue_evidence?: string;
  revenue_currency?: string;
};

export type AffiliateLinkPayload = {
  product_id?: string;
  slug?: string;
  target_url?: string;
  context_key?: string;
  status?: string;
  service_key?: string;
  position?: string;
  commission_note?: string;
  revenue_note?: string;
  revenue_amount?: number;
  revenue_evidence?: string;
  revenue_currency?: string;
};

export function createAffiliateProduct(payload: AffiliateProductPayload): Promise<AffiliateProduct> {
  return apiRequest<AffiliateProduct>('/api/affiliate/products', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateAffiliateProduct(
  id: string,
  payload: AffiliateProductPayload,
): Promise<AffiliateProduct> {
  return apiRequest<AffiliateProduct>(`/api/affiliate/products/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteAffiliateProduct(id: string): Promise<void> {
  return apiRequest<void>(`/api/affiliate/products/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function listAffiliateLinks(): Promise<AffiliateLink[]> {
  return apiRequest<AffiliateLink[]>('/api/affiliate/links');
}

export function createAffiliateLink(payload: AffiliateLinkPayload): Promise<AffiliateLink> {
  return apiRequest<AffiliateLink>('/api/affiliate/links', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateAffiliateLink(
  id: string,
  payload: AffiliateLinkPayload,
): Promise<AffiliateLink> {
  return apiRequest<AffiliateLink>(`/api/affiliate/links/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteAffiliateLink(id: string): Promise<void> {
  return apiRequest<void>(`/api/affiliate/links/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function getAffiliateClicks(days = 30, siteKey?: string): Promise<AffiliateClicksReport> {
  const params = new URLSearchParams({ days: String(days) });
  if (siteKey) params.set('site_key', siteKey);
  return apiRequest<AffiliateClicksReport>(`/api/analytics/affiliate-clicks?${params.toString()}`);
}
