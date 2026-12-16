import { apiRequest } from '../../../services/api';

export type DealPlacement = {
  code: string;
  service_key: string;
  slug: string;
  label: string;
  page_type: string;
  description: string;
};

export type Deal = {
  id: string;
  service_key: string;
  source: string;
  source_product_id: string;
  shop_id: string;
  shop_name?: string;
  shop_type: string;
  name: string;
  image?: string;
  current_price: number;
  original_price?: number | null;
  discount_percent?: number | null;
  commission_percent?: number | null;
  estimated_commission?: number | null;
  estimated_commission_note?: string;
  sales?: number | null;
  rating?: number | null;
  stock?: number | null;
  promo_expires_at?: string | null;
  affiliate_link: string;
  affiliate_link_slug?: string;
  category?: string;
  keywords?: string[];
  sync_time?: string;
  updated_at?: string;
  enabled: boolean;
  link_status?: string;
  is_visible: boolean;
  status: string;
  hidden_reasons: string[];
  visibility_status: string;
  score: number;
  score_reasons: string[];
  expiring_soon: boolean;
  disclosure?: string;
  is_test?: boolean;
  click_url?: string;
};

export type DealListResponse = {
  total: number;
  deals: Deal[];
  warnings: Array<{ deal_id: string; name: string; service_key: string; reasons: string[] }>;
  evaluated_at: string;
};

export type DealProvider = {
  provider: string;
  status: string;
  permission_verified?: boolean;
  endpoint?: string;
  missing_env?: string[];
  http_status?: number | null;
  message?: string;
  note?: string;
  probed_at?: string;
  checked_at?: string;
};

export type DealProviderStatus = {
  providers: DealProvider[];
  auto_sync_ready: boolean;
  message: string;
  checked_at: string;
};

export type DealCart = {
  id: string;
  service_key: string;
  name: string;
  note: string;
  deal_ids: string[];
  deals: Deal[];
  enabled: boolean;
  start_at?: string | null;
  end_at?: string | null;
  deal_count: number;
  estimated_commission_total?: number | null;
  estimated_commission_note?: string;
  created_at?: string;
  updated_at?: string;
};

export type DealAssignment = {
  id: string;
  placement_code: string;
  service_key: string;
  cart_id: string;
  enabled: boolean;
  starts_at?: string | null;
  ends_at?: string | null;
  created_at?: string;
};

export type DealSummary = {
  total_deals: number;
  real_deals: number;
  test_deals: number;
  total_carts: number;
  total_assignments: number;
  hidden_reasons: Record<string, number>;
  max_age_hours: number;
  evaluated_at?: string;
  by_service: Record<string, { total: number; visible: number; hidden: number; test: number; real: number }>;
};

export type DealWidgetPayload = {
  placement: { code: string; service_key: string; label: string };
  service_key: string;
  cart: { id: string; name: string } | null;
  disclosure: string;
  items: Array<{
    id: string;
    name: string;
    image: string;
    current_price: number;
    original_price?: number | null;
    discount_percent?: number | null;
    commission_percent?: number | null;
    estimated_commission?: number | null;
    sales?: number | null;
    rating?: number | null;
    stock?: number | null;
    shop_name: string;
    shop_type: string;
    score?: number | null;
    promo_expires_at?: string | null;
    click_url: string;
    target: string;
    rel: string;
    affiliate_disclosure: string;
  }>;
  empty_state: { code: string; message: string } | null;
  generated_at: string;
  cache_ttl_seconds: number;
};

export type DealEmbed = {
  placement: DealPlacement;
  embed_html: string;
  api_url: string;
  script_url: string;
  disclosure: string;
  environment: 'staging' | 'production' | string;
  is_production_ready: boolean;
  note: string;
};

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return;
    search.set(key, String(value));
  });
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export function getDealSummary(): Promise<DealSummary> {
  return apiRequest<DealSummary>('/api/deal-vault/summary');
}

export function getDealProviders(probe = false): Promise<DealProviderStatus> {
  return apiRequest<DealProviderStatus>(`/api/deal-vault/providers${query({ probe: probe ? 1 : undefined })}`);
}

export function probeShopee(): Promise<DealProvider> {
  return apiRequest<DealProvider>('/api/deal-vault/providers/shopee/probe', { method: 'POST' });
}

export function syncDealProvider(payload: {
  service_key: string;
  provider: string;
  keywords?: string[];
  limit?: number;
}): Promise<Record<string, unknown>> {
  return apiRequest('/api/deal-vault/sync', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getDealTaxonomy(serviceKey: string): Promise<{
  service_key: string;
  categories: string[];
  keywords: string[];
  placement_prefix: string;
  placements: DealPlacement[];
}> {
  return apiRequest(`/api/deal-vault/taxonomy${query({ service_key: serviceKey })}`);
}

export function listPlacements(serviceKey?: string): Promise<DealPlacement[]> {
  return apiRequest<DealPlacement[]>(`/api/deal-vault/placements${query({ service_key: serviceKey })}`);
}

export function getPlacementEmbed(code: string): Promise<DealEmbed> {
  return apiRequest<DealEmbed>(`/api/deal-vault/placements/${encodeURIComponent(code)}/embed`);
}

export function listDeals(
  params: Record<string, string | number | boolean | undefined | null> = {},
): Promise<DealListResponse> {
  return apiRequest<DealListResponse>(`/api/deal-vault/deals${query(params)}`);
}

export function importDeals(payload: {
  service_key: string;
  source?: string;
  items: Array<Record<string, unknown>>;
}): Promise<{ service_key: string; source: string; created: number; updated: number; deals: Deal[] }> {
  return apiRequest('/api/deal-vault/deals/import', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateDeal(id: string, payload: Record<string, unknown>): Promise<Deal> {
  return apiRequest<Deal>(`/api/deal-vault/deals/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function getDealHistory(id: string): Promise<{ deal_id: string; history: Array<Record<string, unknown>> }> {
  return apiRequest(`/api/deal-vault/deals/${encodeURIComponent(id)}/history`);
}

export function listCarts(serviceKey?: string): Promise<{ total: number; carts: DealCart[] }> {
  return apiRequest(`/api/deal-vault/carts${query({ service_key: serviceKey })}`);
}

export function createCart(payload: {
  service_key: string;
  name: string;
  note?: string;
  deal_ids?: string[];
  enabled?: boolean;
  start_at?: string;
  end_at?: string;
}): Promise<DealCart> {
  return apiRequest<DealCart>('/api/deal-vault/carts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateCart(id: string, payload: Record<string, unknown>): Promise<DealCart> {
  return apiRequest<DealCart>(`/api/deal-vault/carts/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteCart(id: string): Promise<void> {
  return apiRequest<void>(`/api/deal-vault/carts/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function listAssignments(serviceKey?: string): Promise<{ total: number; assignments: DealAssignment[] }> {
  return apiRequest(`/api/deal-vault/assignments${query({ service_key: serviceKey })}`);
}

export function createAssignment(payload: {
  placement_code: string;
  cart_id: string;
  enabled?: boolean;
  starts_at?: string;
  ends_at?: string;
}): Promise<DealAssignment> {
  return apiRequest<DealAssignment>('/api/deal-vault/assignments', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteAssignment(id: string): Promise<void> {
  return apiRequest<void>(`/api/deal-vault/assignments/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export async function fetchDealWidget(placement: string): Promise<DealWidgetPayload> {
  const res = await fetch(`/api/public/deal-widget?placement=${encodeURIComponent(placement)}`);
  if (!res.ok) throw new Error(`Không tải được widget (HTTP ${res.status}).`);
  return (await res.json()) as DealWidgetPayload;
}
