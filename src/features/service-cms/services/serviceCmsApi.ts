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
  public_url: string;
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
  public_url: string;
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
  real_events: number;
  sample_events: number;
  smoke_events: number;
  excluded_events: number;
  sample_views: number;
  smoke_views: number;
  sample_actions: number;
  smoke_actions: number;
  visitors?: number;
  data_status: 'real' | 'sample' | 'not_connected' | string;
};

export type DataStatus = 'real' | 'partial' | 'sample' | 'not_connected' | string;

export type HlcpSummarySnapshot = {
  status: 'ok' | 'stale' | 'invalid' | 'unreachable' | 'not_configured' | 'not_connected' | string;
  source: string;
  source_label: string;
  endpoint?: string | null;
  requested_period_from?: string;
  requested_period_to?: string;
  period_from?: string;
  period_to?: string;
  period_match?: boolean;
  data_state?: string | null;
  updated_at?: string | null;
  fetched_at?: string | null;
  last_good_at?: string | null;
  last_attempt_at?: string | null;
  stale: boolean;
  cached: boolean;
  error?: string | null;
  metrics?: Record<string, number | null> | null;
  note?: string;
};

export type HlcpReconciliationRow = {
  metric: string;
  cms_events: { source: string; source_label: string; metric: string; value: number };
  satellite_summary: { source: string; source_label: string; metric: string; value: number };
  match: boolean;
  delta: number;
};

export type HlcpReconciliation = {
  method_note: string;
  rows: HlcpReconciliationRow[];
  has_discrepancy: boolean;
};

export type ServiceDashboardSources = {
  cms_events: {
    source: string;
    source_label: string;
    data_status: string;
    events: number;
    real_events: number;
    views: number;
    visitors?: number;
    affiliate_clicks: number;
  };
  satellite_summary: HlcpSummarySnapshot;
};

export type ServiceHealth = {
  service_key: string;
  status: string;
  target: string;
  thresholds?: { slow_ms: number; timeout_ms: number };
  quality?: string | null;
  uptime_note?: string;
  probe_enabled?: boolean;
  probe_disabled_reason?: string | null;
  status_code?: number | null;
  response_ms?: number | null;
  last_error?: string | null;
  checked_at?: string | null;
  cached?: boolean;
  note?: string | null;
};

export type CmsHealth = {
  status: string;
  db: string;
  timestamp: string;
  thresholds?: { slow_ms: number; timeout_ms: number };
  cpu_count?: number;
  load_avg?: number[] | null;
  memory?: Record<string, unknown> | null;
  disk?: Record<string, unknown> | null;
  uptime_seconds?: number;
  uptime_note?: string;
  log?: Record<string, unknown>;
};

export type MetricRow = {
  events: number;
  views: number;
  actions: number;
  cta_clicks: number;
  utility_uses: number;
  affiliate_clicks: number;
  real_events: number;
  sample_events: number;
  smoke_events: number;
  excluded_events: number;
  data_status: string;
  [key: string]: unknown;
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
  generated_at: string;
  period: { from?: string; to?: string; days?: number; timezone?: string; site_key?: string };
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  by_event_type: Array<{ event_type: string; count: number }>;
  by_day: Array<Record<string, unknown>>;
  by_week: Array<Record<string, unknown>>;
  by_channel: MetricRow[];
  by_source: MetricRow[];
  by_device: MetricRow[];
  top_pages: MetricRow[];
  top_content: MetricRow[];
  top_utilities: MetricRow[];
  top_cta: MetricRow[];
  affiliate: {
    links: AffiliateLinkStat[];
    products: Array<Record<string, unknown>>;
    total_clicks: number;
    sample_clicks_total?: number;
    smoke_clicks_total?: number;
    recorded_revenue_total?: number | null;
    recorded_revenue_currency?: string | null;
    links_with_revenue_evidence?: number;
    revenue_note?: string;
  };
  health: ServiceHealth;
  sources?: ServiceDashboardSources;
  reconciliation?: HlcpReconciliation;
  hlcp?: {
    manifest?: Record<string, unknown>;
    health?: Record<string, unknown>;
    summary?: HlcpSummarySnapshot;
  };
  content_plan_summary: Record<string, unknown>;
};

export type ServiceOverviewCard = {
  key: string;
  name: string;
  brand?: string;
  domain: string;
  public_url: string;
  status: string;
  kind: string;
  admin_url: string;
  admin_enabled: boolean;
  admin_ready: boolean;
  connected: boolean;
  service: ServiceConfig;
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  sources?: ServiceDashboardSources;
  reconciliation?: HlcpReconciliation;
  hlcp?: {
    manifest?: Record<string, unknown>;
    health?: Record<string, unknown>;
    summary?: HlcpSummarySnapshot;
  };
  health: ServiceHealth;
  content_plan_summary: Record<string, unknown>;
};

export type ServiceOverview = {
  generated_at: string;
  period: { from?: string; to?: string; days?: number; timezone?: string; site_key?: string };
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  services: ServiceOverviewCard[];
  health: {
    cms: CmsHealth;
    services: ServiceHealth[];
  };
  content_plan_summary: Record<string, unknown>;
};

export type ServiceReports = {
  generated_at: string;
  period: { from?: string; to?: string; days?: number; timezone?: string; site_key?: string };
  service_key: string;
  group_by: string;
  channel?: string | null;
  available_channels: string[];
  definitions: Record<string, string>;
  data_status: DataStatus;
  data_note: string;
  totals: MetricTotals;
  rows: MetricRow[];
};

export type HouseAndLifeSummary = {
  site_key: string;
  generated_at: string;
  events_total: number;
  provenance: { real: number; sample: number; smoke: number };
  by_event_type: Record<string, { real: number; sample: number; smoke: number; total: number }>;
  sources_real: Record<string, number>;
  channels_real: Record<string, number>;
  devices_real: Record<string, number>;
  real_visitors: number;
  kpis_real: {
    page_views: number;
    returning_page_views: number;
    return_rate_percent: number;
    house_clicks: number;
    house_clicks_by_location: Record<string, number>;
    utility_uses: number;
    utility_uses_by_tool: Record<string, number>;
    game_plays: number;
    game_duration_seconds_total: number;
    affiliate_clicks: number;
    life_registrations: number;
    house_lead_submits: number;
    life_registrations_stored_real: number;
  };
  registrations: {
    total: number;
    test: number;
    real: number;
    by_service: Record<string, { total: number; real: number; test: number }>;
  };
  deal_placement: string;
  games_status: string;
  note: string;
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
  metrics: { views: number; clicks: number; utility_uses: number; affiliate_clicks: number };
  metrics_source: string;
  decision: string;
  decision_note: string;
  scheduled_date: string;
};

export type ContentPlanSummary = {
  start_date?: string;
  review_date?: string;
  source?: string;
  total: number;
  total_days: number;
  published: number;
  pending_approval: number;
  approved: number;
  with_decision: number;
  metrics_not_connected: number;
};

export type ContentPlan = {
  start_date: string;
  review_day: number;
  review_date: string;
  total_days: number;
  metric_fields: string[];
  decision_rule: string;
  source: string;
  updated_at?: string | null;
  items: ContentPlanItem[];
  summary: ContentPlanSummary;
};

export type SatelliteValidationEntry = {
  file: string;
  service_key?: string;
  slug?: string;
  title?: string;
  valid?: boolean;
  errors: string[];
};

export type SatelliteArticle = {
  service_key: string;
  slug: string;
  title: string;
  meta_title: string;
  meta_description: string;
  excerpt: string;
  body_html: string;
  canonical_path: string;
  canonical_url: string;
  domain_configured: boolean;
  public_url: string;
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
};

export type SatelliteReport = {
  report: SatelliteValidationEntry[];
  errors: SatelliteValidationEntry[];
  total: number;
  valid: number;
  articles: SatelliteArticle[];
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
  cms: CmsHealth;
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

export function getHouseAndLifeSummary(): Promise<HouseAndLifeSummary> {
  return apiRequest<HouseAndLifeSummary>('/api/house-and-life/summary');
}
