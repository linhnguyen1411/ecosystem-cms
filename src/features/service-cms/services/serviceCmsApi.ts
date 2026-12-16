import { apiRequest } from '../../../services/api';

export type ServiceConfig = {
  id?: string | null;
  key: string;
  name: string;
  domain: string;
  kind: string;
  status: string;
  path: string;
  features: Record<string, unknown>;
  admin_url: string;
  admin_enabled: boolean;
  hotline: string;
  notes: string;
  brand?: string;
  config?: Record<string, unknown>;
  configured?: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

export type ServiceConfigPayload = Partial<{
  name: string;
  domain: string;
  kind: string;
  status: string;
  hotline: string;
  admin_url: string;
  admin_enabled: boolean;
  path: string;
  features: Record<string, unknown>;
  notes: string;
  brand: string;
}>;

export type MetricTotals = {
  events: number;
  views: number;
  actions: number;
  cta_clicks: number;
  utility_uses: number;
  affiliate_clicks: number;
  leads: number;
  call_clicks: number;
  zalo_clicks: number;
  contacts: number;
  contact_rate: number;
  lead_rate: number;
  real_events: number;
  sample_events: number;
  sample_views: number;
  sample_actions: number;
  visitors?: number;
  data_status: 'real' | 'sample' | 'not_connected' | string;
};

export type DataStatus = 'real' | 'sample' | 'not_connected' | string;

export type ServiceHealth = {
  service_key: string;
  status: string;
  target: string;
  status_code?: number | null;
  response_ms?: number | null;
  last_error?: string | null;
  checked_at?: string | null;
  note?: string | null;
};

export type AffiliateLinkStat = {
  link_id: string;
  slug: string;
  product_id?: string | null;
  product_name?: string | null;
  provider?: string | null;
  context_key?: string | null;
  service_key?: string;
  position?: string;
  status?: string;
  commission_note?: string;
  revenue_note?: string;
  revenue_recorded?: number | null;
  revenue_evidence_present?: boolean;
  revenue_recorded_status?: string;
  revenue_currency?: string | null;
  clicks: number;
  real_clicks: number;
  sample_clicks: number;
  last_click_at?: string | null;
};

export type ServiceDashboard = {
  service: ServiceConfig;
  period: { from?: string; to?: string; days?: number; [key: string]: unknown };
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  by_event_type: Array<{ event_type: string; count: number }>;
  by_day: Array<Record<string, unknown>>;
  by_week: Array<Record<string, unknown>>;
  by_channel: Array<Record<string, unknown>>;
  by_source: Array<Record<string, unknown>>;
  by_device: Array<Record<string, unknown>>;
  top_pages: Array<Record<string, unknown>>;
  top_content: Array<Record<string, unknown>>;
  top_utilities: Array<Record<string, unknown>>;
  top_cta: Array<Record<string, unknown>>;
  affiliate: {
    links: AffiliateLinkStat[];
    products: Array<Record<string, unknown>>;
    total_clicks: number;
    recorded_revenue_total?: number | null;
    recorded_revenue_currency?: string | null;
    links_with_revenue_evidence?: number;
    revenue_note?: string;
  };
  health: ServiceHealth;
  content_plan_summary: Record<string, unknown>;
};

export type ServiceOverview = {
  generated_at: string;
  period: Record<string, unknown>;
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  by_service: Array<Record<string, unknown>>;
  by_channel: Array<Record<string, unknown>>;
  by_day: Array<Record<string, unknown>>;
  services: Array<{
    key: string;
    name: string;
    brand?: string;
    domain: string;
    status: string;
    kind: string;
    admin_url: string;
    admin_enabled: boolean;
    service: ServiceConfig;
    data_status: DataStatus;
    data_note: string;
    totals: MetricTotals;
    by_channel: Array<Record<string, unknown>>;
    affiliate: {
      total_clicks: number;
      links: number;
      products: number;
      recorded_revenue_total?: number | null;
      links_with_revenue_evidence?: number;
    };
    health: ServiceHealth;
    content_plan_summary: Record<string, unknown>;
  }>;
  health: {
    cms: Record<string, unknown>;
    services: ServiceHealth[];
  };
  content_plan_summary: Record<string, unknown>;
};

export type ServiceReports = {
  generated_at: string;
  period: Record<string, unknown>;
  service_key: string;
  group_by: string;
  channel?: string | null;
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  rows: Array<Record<string, unknown>>;
};

export type ContentPlanItem = {
  id: string;
  service_key: string;
  day: number;
  title: string;
  content_type: string;
  channel: string;
  distribution_source: string;
  target_bds_url: string;
  status: string;
  approval_status: string;
  approval_note?: string;
  metrics: { views: number; clicks: number; affiliate_clicks: number; leads: number; orders: number };
  metrics_source: string;
  decision: string;
  decision_note: string;
  scheduled_date: string;
};

export type ContentPlan = {
  start_date: string;
  review_day: number;
  review_date: string;
  decision_rule: string;
  source: string;
  updated_at?: string | null;
  items: ContentPlanItem[];
  summary: Record<string, unknown>;
};

export type SatelliteReport = {
  report: Array<{
    file: string;
    service_key: string;
    slug: string;
    title: string;
    valid: boolean;
    errors: string[];
  }>;
  errors: Array<Record<string, unknown>>;
  total: number;
  valid: number;
  articles: Array<{
    service_key: string;
    slug: string;
    title: string;
    canonical_path: string;
    author: string;
    published_at: string;
    updated_at: string;
    approval_status: string;
    approval_note: string;
    public_visible: boolean;
    robots: string;
    sitemap: boolean;
    internal_links: Array<{ href: string; anchor: string }>;
    bds_links: Array<{ href: string; anchor: string; context?: string }>;
    affiliate_links: Array<{ href: string; anchor: string; rel?: string }>;
    sources: string[];
  }>;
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

export function listServices(): Promise<ServiceConfig[]> {
  return apiRequest<ServiceConfig[]>('/api/service-cms/services');
}

export function updateService(key: string, payload: ServiceConfigPayload): Promise<ServiceConfig> {
  return apiRequest<ServiceConfig>(`/api/service-cms/services/${encodeURIComponent(key)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function getServiceOverview(params: { days?: number; probe?: boolean } = {}): Promise<ServiceOverview> {
  return apiRequest<ServiceOverview>(`/api/service-cms/overview${query({ days: params.days, probe: params.probe ? 1 : undefined })}`);
}

export function getServiceDashboard(
  key: string,
  params: { days?: number; probe?: boolean } = {},
): Promise<ServiceDashboard> {
  return apiRequest<ServiceDashboard>(
    `/api/service-cms/services/${encodeURIComponent(key)}/dashboard${query({ days: params.days, probe: params.probe ? 1 : undefined })}`,
  );
}

export function getServiceReports(params: {
  days?: number;
  service_key?: string;
  group_by?: string;
  channel?: string;
}): Promise<ServiceReports> {
  return apiRequest<ServiceReports>(`/api/service-cms/reports${query(params)}`);
}

export function getServiceHealth(probe = false): Promise<{
  generated_at: string;
  cms: Record<string, unknown>;
  services: ServiceHealth[];
}> {
  return apiRequest(`/api/service-cms/health${query({ probe: probe ? 1 : undefined })}`);
}

export function getServiceHealthOne(key: string, probe = false): Promise<ServiceHealth> {
  return apiRequest<ServiceHealth>(
    `/api/service-cms/services/${encodeURIComponent(key)}/health${query({ probe: probe ? 1 : undefined })}`,
  );
}

export function getContentPlan(startDate?: string): Promise<ContentPlan> {
  return apiRequest<ContentPlan>(`/api/service-cms/content-plan${query({ start_date: startDate })}`);
}

export function saveContentPlan(payload: { start_date: string; items: Array<Record<string, unknown>> }): Promise<ContentPlan> {
  return apiRequest<ContentPlan>('/api/service-cms/content-plan', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function patchContentPlanItem(
  itemId: string,
  payload: Partial<{
    title: string;
    content_type: string;
    channel: string;
    distribution_source: string;
    target_bds_url: string;
    status: string;
    approval_status: string;
    approval_note: string;
    metrics: Record<string, number>;
    metrics_source: string;
    decision: string;
    decision_note: string;
    day: number;
  }>,
): Promise<ContentPlan> {
  return apiRequest<ContentPlan>(`/api/service-cms/content-plan/items/${encodeURIComponent(itemId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function getSatelliteReport(): Promise<SatelliteReport> {
  return apiRequest<SatelliteReport>('/api/service-cms/satellite/articles');
}
